#!/usr/bin/env python3
"""Pipeline ETL Olist : ingestion (CSV -> staging) puis transformation (staging -> clean_final).

    python etl/pipeline.py --data data --db postgresql://postgres:MOT_DE_PASSE@localhost:5432/olist_dw

- SQL exécuté : sql/01_staging/01_creation_staging.sql et sql/02_clean/01_transformations.sql
- journal : ctl.file_ingestion (un fichier par ligne) et ctl.journal (transformations, étapes, total)
- chargement complet (par défaut) : clean_final est reconstruit
- chargement incrémental : --mode incremental [--jusqu-a AAAA-MM-JJ] ajoute les commandes du lot suivant
  (--reinitialiser vide clean_final pour recommencer la simulation)
- un fichier inchangé n'est pas rechargé (--force pour forcer)
- si un fichier est en erreur, la transformation n'est pas lancée
- la transformation est en une transaction : en cas d'erreur, clean_final garde sa version précédente
"""
import argparse
import csv
import datetime as dt
import hashlib
import os
import sys
import time
import uuid
from pathlib import Path

import psycopg2
from psycopg2 import sql

sys.path.append(str(Path(__file__).resolve().parent.parent / "audit"))   # olist_meta.py de la partie 2
from olist_meta import DICT, FILES

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
SQL_STAGING = SQL_DIR / "01_staging" / "01_creation_staging.sql"
SQL_CLEAN = SQL_DIR / "02_clean" / "01_transformations.sql"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def inspect(path, expected):
    """Contrôle l'en-tête et compte les enregistrements (les commentaires peuvent tenir sur plusieurs lignes)."""
    csv.field_size_limit(10**7)
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        if header != expected:
            raise ValueError(f"colonnes inattendues : {header}")
        return sum(1 for row in reader if row)


def already_loaded(cur, table, digest, rows_file):
    """Vrai si staging contient déjà toutes les lignes du fichier et que celui-ci n'a pas changé.

    Sans historique (table chargée par la partie 2), seul le nombre de lignes est comparé.
    """
    cur.execute("SELECT to_regclass(%s)", (f"staging.{table}",))
    if cur.fetchone()[0] is None:
        return False
    cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("staging", table)))
    if cur.fetchone()[0] != rows_file:
        return False
    cur.execute("""SELECT file_sha256 FROM ctl.file_ingestion
                   WHERE table_name = %s AND status IN ('OK','INCHANGE')
                   ORDER BY ingestion_id DESC LIMIT 1""", (table,))
    last = cur.fetchone()
    return last is None or last[0] == digest


def load(cur, table, path, columns):
    target = sql.Identifier("staging", table)
    cols = sql.SQL(", ").join(sql.Identifier(c) for c in columns)
    definitions = sql.SQL(", ").join(sql.SQL("{} text").format(sql.Identifier(c)) for c in columns)
    # table tampon : COPY rapide et numérotation des lignes dans l'ordre du fichier
    cur.execute(sql.SQL("CREATE TEMP TABLE tmp_load ({}, _row_num bigserial) ON COMMIT DROP").format(definitions))
    copy = sql.SQL("COPY tmp_load ({}) FROM STDIN WITH (FORMAT csv, HEADER true, FORCE_NULL ({}))").format(cols, cols)
    with open(path, encoding="utf-8-sig", newline="") as f:
        cur.copy_expert(copy.as_string(cur), f)
    cur.execute(sql.SQL("TRUNCATE {}").format(target))
    cur.execute(sql.SQL("""INSERT INTO {} ({}, _source_file, _loaded_at, _row_num)
        SELECT {}, %s, to_char(now(), 'YYYY-MM-DD HH24:MI:SS'), _row_num FROM tmp_load""")
                .format(target, cols, cols), (path.name,))
    return cur.rowcount


def journal(conn, batch_id, etape, status, table=None, entree=None, sortie=None, error=None, duration=None):
    with conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO ctl.journal
            (batch_id, etape, table_name, lignes_entree, lignes_sortie, status, error, duration_s)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (batch_id, etape, table, entree, sortie, status, error, duration))


def ingest(conn, batch_id, data_dir, force):
    """CSV -> staging. Retourne le nombre de fichiers en erreur."""
    print("\n[1/2] Ingestion CSV -> staging")
    start, failures, total = time.time(), 0, 0
    for table, stem in FILES.items():
        path = Path(data_dir) / f"{stem}.csv"
        t0 = time.time()
        digest = rows_file = rows_loaded = error = None
        try:
            if not path.exists():
                raise FileNotFoundError(f"fichier absent : {path.name}")
            columns = list(DICT[table])
            digest = sha256(path)
            rows_file = inspect(path, columns)
            with conn, conn.cursor() as cur:          # transaction : commit ou rollback complet
                if not force and already_loaded(cur, table, digest, rows_file):
                    status, rows_loaded = "INCHANGE", 0
                else:
                    rows_loaded = load(cur, table, path, columns)
                    if rows_loaded != rows_file:
                        raise ValueError(f"écart de volume : fichier {rows_file}, table {rows_loaded}")
                    status = "OK"
            total += rows_loaded
        except Exception as exc:
            status, error = "ERREUR", str(exc).strip()
            failures += 1
        duration = round(time.time() - t0, 2)
        with conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO ctl.file_ingestion
                (batch_id, table_name, file_name, file_sha256, rows_file, rows_loaded, status, error, duration_s)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (batch_id, table, path.name, digest, rows_file, rows_loaded, status, error, duration))
        print(f"  {table:12s} {status:9s} fichier={rows_file}  chargées={rows_loaded}  {duration}s  {error or ''}")
    journal(conn, batch_id, "ingestion", "ERREUR" if failures else "OK", sortie=total,
            error=f"{failures} fichier(s) en erreur" if failures else None, duration=round(time.time() - start, 2))
    return failures


def transform(conn, batch_id):
    """staging -> clean_final. Retourne True si la transformation a réussi."""
    print("\n[2/2] Transformation staging -> clean_final")
    start = time.time()
    try:
        volumes = []
        with conn, conn.cursor() as cur:          # tout réussit, ou rien n'est modifié
            cur.execute(SQL_CLEAN.read_text(encoding="utf-8"))
            for t in FILES:
                cur.execute(f"SELECT (SELECT count(*) FROM staging.{t}), (SELECT count(*) FROM clean_final.{t})")
                volumes.append((t, *cur.fetchone()))
            cur.execute("""SELECT table_name, regle, motif, count(*) FROM clean_final.rejets
                           GROUP BY 1, 2, 3 ORDER BY 2, 1""")
            rejets = cur.fetchall()
            cur.execute("SELECT (max(order_purchase_timestamp) + interval '1 day')::date FROM clean_final.orders")
            set_watermark(cur, cur.fetchone()[0], batch_id)
    except Exception as exc:
        journal(conn, batch_id, "transformation", "ERREUR", error=str(exc).strip(),
                duration=round(time.time() - start, 2))
        print(f"  ERREUR : {str(exc).strip()}")
        return False
    for t, entree, sortie in volumes:
        journal(conn, batch_id, "transformation", "OK", t, entree, sortie)
        print(f"  {t:12s} staging={entree:>9}  clean_final={sortie:>9}  écart={sortie - entree}")
    print("\n  Rejets (détail dans clean_final.rejets)")
    for t, regle, motif, n in rejets:
        journal(conn, batch_id, "rejets", "OK", t, sortie=n)
        print(f"  {regle}  {t:12s} {n:>6}  {motif}")
    journal(conn, batch_id, "rejets", "OK", sortie=sum(r[3] for r in rejets))
    duration = round(time.time() - start, 2)
    journal(conn, batch_id, "transformation", "OK", entree=sum(v[1] for v in volumes),
            sortie=sum(v[2] for v in volumes), duration=duration)
    print(f"  durée : {duration}s")
    return True


# Clés primaires de clean_final, dans l'ordre de fusion
KEYS = {
    "translation": ["product_category_name"], "geolocation": ["geolocation_zip_code_prefix"],
    "products": ["product_id"], "sellers": ["seller_id"], "customers": ["customer_id"],
    "orders": ["order_id"], "order_items": ["order_id", "order_item_id"],
    "payments": ["order_id", "payment_sequential"], "reviews": ["review_id"],
}


def set_watermark(cur, borne, batch_id):
    cur.execute("""INSERT INTO ctl.watermark (pipeline, borne, batch_id) VALUES ('olist', %s, %s)
        ON CONFLICT (pipeline) DO UPDATE SET borne = excluded.borne, batch_id = excluded.batch_id, updated_at = now()""",
                (borne, batch_id))


def source_views(cur, debut, fin, geolocation_chargee):
    """Vues temporaires src_* : les lignes de staging qui appartiennent au lot [debut, fin[."""
    def view(table, where, params=()):
        cur.execute(sql.SQL("CREATE TEMP VIEW {} AS SELECT * FROM staging.{} s WHERE " + where)
                    .format(sql.Identifier(f"src_{table}"), sql.Identifier(table)), params)

    # dates en texte AAAA-MM-JJ : comparables sans conversion ; une date illisible part dans le lot (rejet R00)
    view("orders", """(order_purchase_timestamp >= %s AND order_purchase_timestamp < %s)
         OR order_purchase_timestamp IS NULL OR order_purchase_timestamp !~ '^[0-9]{{4}}-'""",
         (debut.isoformat(), fin.isoformat()))
    for table in ("order_items", "payments"):
        view(table, "order_id IN (SELECT order_id FROM pg_temp.src_orders)")
    view("customers", "customer_id IN (SELECT customer_id FROM pg_temp.src_orders)")
    # toutes les versions déjà arrivées des évaluations touchées, pour garder la plus récente
    view("reviews", """review_id IN (SELECT review_id FROM staging.reviews
                                     WHERE order_id IN (SELECT order_id FROM pg_temp.src_orders))
         AND order_id IN (SELECT order_id FROM staging.orders
                          WHERE order_purchase_timestamp < %s OR order_purchase_timestamp !~ '^[0-9]{{4}}-')""",
         (fin.isoformat(),))
    for table in ("products", "sellers", "translation"):        # référentiels : relus à chaque lot
        view(table, "true")
    view("geolocation", "false" if geolocation_chargee else "true")   # volumineux : au premier lot seulement


def merge(cur, table, keys):
    """Insère les nouvelles lignes du lot et met à jour les existantes (upsert sur la clé primaire)."""
    target, source = sql.Identifier("clean_final", table), sql.Identifier("pg_temp", table)
    cur.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (LIKE {} INCLUDING ALL)").format(target, source))
    cur.execute(sql.SQL("SELECT * FROM {} LIMIT 0").format(source))
    columns = [d[0] for d in cur.description]
    updates = sql.SQL(", ").join(sql.SQL("{0} = excluded.{0}").format(sql.Identifier(c))
                                 for c in columns if c not in keys)
    cols = sql.SQL(", ").join(map(sql.Identifier, columns))
    cur.execute(sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {} ON CONFLICT ({}) DO UPDATE SET {}")
                .format(target, cols, cols, source, sql.SQL(", ").join(map(sql.Identifier, keys)), updates))


def incremental(conn, batch_id, jusqu_a):
    """Charge un lot : commandes achetées entre le watermark et la date demandée (incluse)."""
    print("\n[2/2] Chargement incrémental staging -> clean_final")
    start = time.time()
    try:
        with conn, conn.cursor() as cur:       # lot + watermark : une seule transaction
            cur.execute("SELECT borne FROM ctl.watermark WHERE pipeline = 'olist' FOR UPDATE")
            row = cur.fetchone()
            debut = row[0] if row else dt.date(1900, 1, 1)
            if jusqu_a:
                fin = jusqu_a + dt.timedelta(days=1)
            else:
                cur.execute("""SELECT max(left(order_purchase_timestamp, 10)) FROM staging.orders
                               WHERE order_purchase_timestamp ~ '^[0-9]{4}-'""")
                fin = dt.date.fromisoformat(cur.fetchone()[0]) + dt.timedelta(days=1)
            if fin <= debut:
                print(f"  Rien à charger : les commandes avant le {debut} sont déjà chargées")
                volumes = None
            else:
                cur.execute("SELECT to_regclass('clean_final.geolocation')")
                geo = cur.fetchone()[0] is not None
                if geo:
                    cur.execute("SELECT EXISTS (SELECT 1 FROM clean_final.geolocation)")
                    geo = cur.fetchone()[0]
                print(f"  Lot : commandes du {'début' if not row else debut} au {fin - dt.timedelta(days=1)}")
                source_views(cur, debut, fin, geo)
                # mêmes règles que le chargement complet, appliquées aux seules lignes du lot
                script = SQL_CLEAN.read_text(encoding="utf-8")
                script = script.replace("CREATE SCHEMA IF NOT EXISTS clean_final;", "")
                script = script.replace("clean_final.", "pg_temp.").replace("staging.", "pg_temp.src_")
                cur.execute(script.replace("%", "%%"), ())
                cur.execute("CREATE SCHEMA IF NOT EXISTS clean_final")
                volumes = []
                for table, keys in KEYS.items():
                    cur.execute(f"SELECT count(*) FROM pg_temp.{table}")
                    lot = cur.fetchone()[0]
                    merge(cur, table, keys)
                    cur.execute(f"SELECT count(*) FROM clean_final.{table}")
                    volumes.append((table, lot, cur.fetchone()[0]))
                cur.execute("CREATE TABLE IF NOT EXISTS clean_final.rejets (LIKE pg_temp.rejets INCLUDING ALL)")
                cur.execute("""DELETE FROM clean_final.rejets r USING pg_temp.rejets n
                               WHERE r.table_name = n.table_name AND r.row_num = n.row_num""")
                cur.execute("INSERT INTO clean_final.rejets SELECT * FROM pg_temp.rejets")
                # indicateurs qui dépendent de plusieurs lots
                cur.execute("""UPDATE clean_final.reviews r SET is_latest_review_of_order = x.dernier, dq_avant_achat = x.avant
                    FROM (SELECT v.review_id,
                            (row_number() OVER (PARTITION BY v.order_id ORDER BY v.review_answer_timestamp DESC,
                                 v.review_id COLLATE "C" DESC) = 1)::int AS dernier,
                            coalesce(v.review_creation_date < o.order_purchase_timestamp, false)::int AS avant
                          FROM clean_final.reviews v LEFT JOIN clean_final.orders o USING (order_id)) x
                    WHERE r.review_id = x.review_id
                      AND (r.is_latest_review_of_order, r.dq_avant_achat) IS DISTINCT FROM (x.dernier, x.avant)""")
                set_watermark(cur, fin, batch_id)
    except Exception as exc:
        journal(conn, batch_id, "incremental", "ERREUR", error=str(exc).strip(),
                duration=round(time.time() - start, 2))
        print(f"  ERREUR : {str(exc).strip()}")
        return False
    if volumes is None:
        journal(conn, batch_id, "incremental", "IGNORE", error="lot déjà chargé")
        return True
    print(f"  {'table':12s} {'lignes du lot':>14s} {'total clean_final':>18s}")
    for table, lot, total in volumes:
        journal(conn, batch_id, "incremental", "OK", table, lot, total)
        print(f"  {table:12s} {lot:>14} {total:>18}")
    duration = round(time.time() - start, 2)
    journal(conn, batch_id, "incremental", "OK", entree=sum(v[1] for v in volumes), duration=duration)
    print(f"  durée : {duration}s")
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="dossier des fichiers CSV")
    ap.add_argument("--db", default=os.environ.get("OLIST_DB"), help="URL PostgreSQL (ou variable OLIST_DB)")
    ap.add_argument("--force", action="store_true", help="recharger même les fichiers inchangés")
    ap.add_argument("--mode", choices=["complet", "incremental"], default="complet")
    ap.add_argument("--jusqu-a", type=dt.date.fromisoformat, help="dernier jour d'achat du lot (AAAA-MM-JJ)")
    ap.add_argument("--reinitialiser", action="store_true", help="incrémental : vider clean_final avant le lot")
    a = ap.parse_args()
    if a.mode == "complet" and (a.jusqu_a or a.reinitialiser):
        ap.error("--jusqu-a et --reinitialiser exigent --mode incremental")
    if not a.db:
        sys.exit("Indiquez --db ou la variable d'environnement OLIST_DB")

    batch_id = time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6]
    start = time.time()
    conn = psycopg2.connect(a.db.replace("+psycopg2", ""), client_encoding="utf8")
    with conn, conn.cursor() as cur:
        cur.execute(SQL_STAGING.read_text(encoding="utf-8"))

    print(f"Lot {batch_id}")
    ok = ingest(conn, batch_id, a.data, a.force) == 0
    if ok:
        if a.reinitialiser:
            with conn, conn.cursor() as cur:
                cur.execute("DELETE FROM ctl.watermark WHERE pipeline = 'olist'")
                for table in [*KEYS, "rejets"]:
                    cur.execute(f"DROP TABLE IF EXISTS clean_final.{table}")
            print("\nclean_final réinitialisé")
        ok = transform(conn, batch_id) if a.mode == "complet" else incremental(conn, batch_id, a.jusqu_a)
    else:
        journal(conn, batch_id, "transformation", "IGNORE", error="ingestion en erreur")
        print("\n[2/2] Transformation non lancée : corrigez les fichiers en erreur")
    duration = round(time.time() - start, 2)
    journal(conn, batch_id, "pipeline", "OK" if ok else "ERREUR", duration=duration)
    conn.close()
    print(f"\nPipeline {'terminé avec succès' if ok else 'en ERREUR'} en {duration}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
