#!/usr/bin/env python3
"""Q26-Q27 : construction et chargement du Data Warehouse (clean_final -> schéma dw).

    python etl/charger_dw.py --db postgresql://postgres:MOT_DE_PASSE@localhost:5432/olist_dw
    python etl/charger_dw.py --db ... --reinitialiser     # rejeu complet depuis zéro (DROP SCHEMA dw CASCADE)

Exécute dans l'ordre les scripts de sql/03_dw (DDL, dimensions, dim_date, faits, index), chacun dans une
transaction : en cas d'erreur, le script en cours est annulé. Journalise dans ctl.journal (étape « chargement_dw ») :
une ligne par script, une ligne par table (lignes source -> lignes cible) et un total.
Code retour : 0 si tout est OK, 1 sinon.
"""
import argparse
import os
import sys
import time
import uuid
from pathlib import Path

import psycopg2

ETL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ETL_DIR))
import pipeline  # noqa: E402  (pipeline.py de la Partie 3 : fonction journal)

SQL_DW = ETL_DIR.parent / "sql" / "03_dw"
SCRIPTS = ["01_creation_dw.sql", "02_chargement_dimensions.sql", "03_dim_date.sql",
           "04_chargement_faits.sql", "05_index.sql", "07_scd.sql"]

# (table du DW, comptage source, comptage cible) ; les dimensions excluent le membre « inconnu » (-1)
CONTROLES = [
    ("dim_client", "SELECT count(DISTINCT customer_unique_id) FROM clean_final.customers", "SELECT count(*) - 1 FROM dw.dim_client"),
    ("dim_vendeur", "SELECT count(*) FROM clean_final.sellers", "SELECT count(*) - 1 FROM dw.dim_vendeur"),
    ("dim_produit", "SELECT count(*) FROM clean_final.products", "SELECT count(*) - 1 FROM dw.dim_produit"),
    ("dim_geographie", "SELECT count(*) FROM clean_final.geolocation", "SELECT count(*) - 1 FROM dw.dim_geographie"),
    ("fact_ventes", "SELECT count(*) FROM clean_final.order_items", "SELECT count(*) FROM dw.fact_ventes"),
    ("fact_commandes", "SELECT count(*) FROM clean_final.orders", "SELECT count(*) FROM dw.fact_commandes"),
    ("fact_paiements", "SELECT count(*) FROM clean_final.payments", "SELECT count(*) FROM dw.fact_paiements"),
    ("fact_evaluations", "SELECT count(*) FROM clean_final.reviews", "SELECT count(*) FROM dw.fact_evaluations"),
    ("dim_client_scd2", "SELECT count(DISTINCT customer_unique_id) FROM clean_final.customers",
     "SELECT count(DISTINCT customer_unique_id) FROM dw.dim_client_scd2"),
]


def un_entier(conn, sql):
    with conn, conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchone()[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("OLIST_DB"), help="URL PostgreSQL (ou variable OLIST_DB)")
    ap.add_argument("--reinitialiser", action="store_true", help="supprimer le schéma dw avant de tout reconstruire")
    a = ap.parse_args()
    if not a.db:
        sys.exit("Indiquez --db ou la variable d'environnement OLIST_DB")

    conn = psycopg2.connect(a.db.replace("+psycopg2", ""), client_encoding="utf8")
    batch = "dw_" + time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6]
    debut = time.time()
    print(f"Lot {batch}")

    if un_entier(conn, "SELECT to_regclass('clean_final.orders') IS NOT NULL")is False:
        sys.exit("clean_final est vide : lancez d'abord le pipeline (python etl/pipeline.py ...)")

    if a.reinitialiser:
        with conn, conn.cursor() as cur:
            cur.execute("DROP SCHEMA IF EXISTS dw CASCADE")
        print("\nSchéma dw supprimé (rejeu depuis zéro)")

    echecs = 0
    print("\n[1/2] Scripts SQL")
    for nom in SCRIPTS:
        t0 = time.time()
        try:
            with conn, conn.cursor() as cur:          # un script = une transaction
                cur.execute((SQL_DW / nom).read_text(encoding="utf-8"))
            statut, erreur = "OK", None
        except Exception as exc:
            statut, erreur = "ERREUR", str(exc).strip()
            echecs += 1
        duree = round(time.time() - t0, 2)
        pipeline.journal(conn, batch, "chargement_dw", statut, table=nom, error=erreur, duration=duree)
        print(f"  {nom:32s} {statut:7s} {duree}s  {erreur or ''}")
        if erreur:
            break                                      # les scripts suivants dépendent de celui-ci

    if not echecs:
        print("\n[2/2] Volumes : clean_final -> dw")
        for table, q_source, q_cible in CONTROLES:
            source, cible = un_entier(conn, q_source), un_entier(conn, q_cible)
            ok = source == cible
            echecs += not ok
            pipeline.journal(conn, batch, "chargement_dw", "OK" if ok else "ERREUR", table=table,
                             entree=source, sortie=cible,
                             error=None if ok else f"source {source}, cible {cible}")
            print(f"  {table:18s} source={source:>8}  dw={cible:>8}  {'OK' if ok else 'ECART'}")

    duree = round(time.time() - debut, 2)
    pipeline.journal(conn, batch, "chargement_dw", "OK" if not echecs else "ERREUR",
                     error=None if not echecs else f"{echecs} échec(s)", duration=duree)
    conn.close()
    print(f"\nChargement du DW {'terminé avec succès' if not echecs else 'en ERREUR'} en {duree}s")
    sys.exit(0 if not echecs else 1)


if __name__ == "__main__":
    main()