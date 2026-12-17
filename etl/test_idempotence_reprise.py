#!/usr/bin/env python3
"""Q18 : tests d'idempotence et de reprise après échec du pipeline Olist.

    python etl/test_idempotence_reprise.py --data data --db postgresql://postgres:MOT_DE_PASSE@localhost:5432/olist_dw

Le pipeline est lancé pour de vrai, sur la vraie base :
  T1  chargement complet exécuté deux fois : même résultat, fichiers « INCHANGE » à la 2e exécution
  T2  chargement incrémental par lots : relancer un lot déjà chargé ne change rien,
      et le résultat final est identique au chargement complet
  T3  fichier source corrompu : le pipeline s'arrête, clean_final reste intact, la relance réussit
  T4  panne pendant la transformation complète : annulation (rollback), puis reprise
  T5  panne pendant un lot incrémental : annulation des données et du watermark, puis reprise

Empreinte d'une table = nombre de lignes + MD5 de toutes ses lignes triées par clé primaire.
Pour clean_final.rejets, les colonnes qui changent à chaque exécution (rejected_at, _loaded_at) sont exclues.

Résultats : tableau à l'écran et resultats/tests_pipeline.csv.
Durée : plusieurs minutes (geolocation = 1 million de lignes). Ne pas lancer pendant qu'un autre pipeline tourne :
le test réinitialise clean_final.
"""
import argparse
import csv
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import psycopg2

ETL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ETL_DIR))
import pipeline  # noqa: E402  (pipeline.py de la Partie 3)

RESULTATS = []
INC = ["--mode", "incremental"]


# ---------------------------------------------------------------- outils

def verifier(test, verification, ok, observe):
    RESULTATS.append({"test": test, "verification": verification, "observe": observe,
                      "resultat": "OK" if ok else "ECHEC"})
    print(f"  [{'OK' if ok else 'ECHEC'}] {verification} : {observe}")
    return ok


def cli(args, data, db):
    """Lance pipeline.py comme en production. Retourne (code retour, batch_id, sortie)."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, str(ETL_DIR / "pipeline.py"), "--data", str(data), "--db", db, *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    m = re.search(r"^Lot (\S+)", p.stdout, re.M)
    return p.returncode, (m.group(1) if m else None), p.stdout


def requete(conn, sql, params=()):
    with conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def empreinte(conn):
    """{table: (nombre de lignes, md5)} pour les 9 tables de clean_final et pour rejets."""
    res = {}
    for table, keys in pipeline.KEYS.items():
        if requete(conn, "SELECT to_regclass(%s)", (f"clean_final.{table}",))[0][0] is None:
            res[table] = (0, None)
            continue
        res[table] = tuple(requete(conn, f"""SELECT count(*), md5(string_agg(t::text, '|' ORDER BY {', '.join(keys)}))
                                             FROM clean_final.{table} t""")[0])
    if requete(conn, "SELECT to_regclass('clean_final.rejets')")[0][0] is None:
        res["rejets"] = (0, None)
    else:
        res["rejets"] = tuple(requete(conn, """SELECT count(*), md5(string_agg(
                concat_ws(':', table_name, row_num, regle, motif, (ligne - '_loaded_at')::text),
                '|' ORDER BY table_name, row_num, regle)) FROM clean_final.rejets""")[0])
    return res


def ecarts(a, b):
    return [t for t in a if a[t] != b.get(t)]


def compare(a, b):
    return "identique (9 tables + rejets)" if a == b else "écarts : " + ", ".join(ecarts(a, b))


def watermark(conn):
    r = requete(conn, "SELECT borne FROM ctl.watermark WHERE pipeline = 'olist'")
    return r[0][0] if r else None


def avec_panne(fonction, *args):
    """Exécute une étape du pipeline en simulant une panne juste avant le commit.

    set_watermark est le dernier appel de la transaction : tout le travail (tables, fusions, rejets)
    est déjà fait au moment de la panne, c'est le pire cas pour la reprise.
    """
    original = pipeline.set_watermark

    def panne(*a, **k):
        raise RuntimeError("panne simulée juste avant le commit")

    pipeline.set_watermark = panne
    try:
        return fonction(*args)
    finally:
        pipeline.set_watermark = original


# ---------------------------------------------------------------- scénarios

def t1(conn, data, db):
    print("\nT1 - chargement complet exécuté deux fois")
    rc1, _, sortie = cli([], data, db)
    if rc1 != 0:
        print(sortie)
        sys.exit("T1 : la 1re exécution a échoué, corrigez le pipeline avant de lancer les tests")
    ref = empreinte(conn)
    rc2, b2, _ = cli([], data, db)
    inchanges, total = requete(conn, """SELECT count(*) FILTER (WHERE status = 'INCHANGE'), count(*)
                                        FROM ctl.file_ingestion WHERE batch_id = %s""", (b2,))[0]
    verifier("T1", "deux exécutions réussies (code retour 0)", rc2 == 0, f"{rc1} et {rc2}")
    verifier("T1", "2e exécution : fichiers inchangés non rechargés",
             inchanges == total == len(pipeline.FILES), f"{inchanges} INCHANGE sur {total}")
    apres = empreinte(conn)
    verifier("T1", "clean_final identique après la 2e exécution", apres == ref, compare(ref, apres))
    return ref


def t2(conn, data, db, ref):
    print("\nT2 - chargement incrémental par lots")
    cli(INC + ["--reinitialiser", "--jusqu-a", "2017-06-30"], data, db)
    emp1 = empreinte(conn)
    rc, _, _ = cli(INC + ["--jusqu-a", "2017-12-31"], data, db)
    emp2, wm2 = empreinte(conn), watermark(conn)
    verifier("T2", "lot 2 (jusqu'au 31/12/2017) ajoute des commandes", rc == 0 and emp2["orders"][0] > emp1["orders"][0],
             f"{emp1['orders'][0]} -> {emp2['orders'][0]} commandes")
    rc_b, b, _ = cli(INC + ["--jusqu-a", "2017-12-31"], data, db)      # même lot relancé
    statut = requete(conn, "SELECT status FROM ctl.journal WHERE batch_id = %s AND etape = 'incremental'", (b,))
    emp3, wm3 = empreinte(conn), watermark(conn)
    verifier("T2", "relance du lot 2 : ignoré (« lot déjà chargé »)", rc_b == 0 and statut == [("IGNORE",)],
             f"code {rc_b}, journal {[s[0] for s in statut]}")
    verifier("T2", "relance du lot 2 : données et watermark inchangés", emp3 == emp2 and wm3 == wm2,
             compare(emp2, emp3) + f" ; watermark {wm3}")
    rc_c, _, _ = cli(INC, data, db)                                    # dernier lot
    emp4 = empreinte(conn)
    verifier("T2", "dernier lot : résultat identique au chargement complet", rc_c == 0 and emp4 == ref, compare(ref, emp4))
    return emp2


def t3(conn, data, db, ref):
    print("\nT3 - fichier source corrompu")
    tmp = Path(tempfile.mkdtemp(prefix="olist_test_"))
    try:
        for stem in pipeline.FILES.values():
            shutil.copy2(Path(data) / f"{stem}.csv", tmp)
        f = tmp / f"{pipeline.FILES['sellers']}.csv"
        f.write_text(f.read_text(encoding="utf-8-sig").replace("seller_id", "seller_identifiant", 1), encoding="utf-8")
        staging_avant = requete(conn, "SELECT count(*) FROM staging.sellers")[0][0]
        rc, b, _ = cli([], tmp, db)
        fichier = requete(conn, "SELECT status FROM ctl.file_ingestion WHERE batch_id = %s AND table_name = 'sellers'", (b,))
        transfo = requete(conn, "SELECT status FROM ctl.journal WHERE batch_id = %s AND etape = 'transformation'", (b,))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    verifier("T3", "pipeline en erreur (code retour 1)", rc == 1, f"code {rc}")
    verifier("T3", "journal : sellers = ERREUR, transformation = IGNORE",
             fichier == [("ERREUR",)] and transfo == [("IGNORE",)],
             f"sellers {[s[0] for s in fichier]}, transformation {[s[0] for s in transfo]}")
    staging_apres = requete(conn, "SELECT count(*) FROM staging.sellers")[0][0]
    verifier("T3", "staging.sellers intact", staging_apres == staging_avant, f"{staging_avant} -> {staging_apres} lignes")
    apres = empreinte(conn)
    verifier("T3", "clean_final intact", apres == ref, compare(ref, apres))
    rc2, _, _ = cli([], data, db)                                      # reprise avec les bons fichiers
    final = empreinte(conn)
    verifier("T3", "reprise avec les bons fichiers", rc2 == 0 and final == ref, f"code {rc2} ; " + compare(ref, final))


def t4(conn, ref):
    print("\nT4 - panne pendant la transformation complète")
    wm = watermark(conn)
    batch = "test_panne_" + uuid.uuid4().hex[:6]
    ok = avec_panne(pipeline.transform, conn, batch)
    erreur = requete(conn, "SELECT status, error FROM ctl.journal WHERE batch_id = %s AND etape = 'transformation'", (batch,))
    apres = empreinte(conn)
    verifier("T4", "transformation en erreur et journalisée",
             ok is False and len(erreur) == 1 and erreur[0][0] == "ERREUR" and "panne simulée" in (erreur[0][1] or ""),
             f"retour {ok}, journal {erreur}")
    verifier("T4", "clean_final et watermark intacts (rollback)", apres == ref and watermark(conn) == wm,
             compare(ref, apres) + f" ; watermark {watermark(conn)}")
    ok2 = pipeline.transform(conn, "test_reprise_" + uuid.uuid4().hex[:6])
    final = empreinte(conn)
    verifier("T4", "reprise : transformation réussie, même résultat", ok2 is True and final == ref, compare(ref, final))


def t5(conn, data, db, ref, emp_lot2):
    print("\nT5 - panne pendant un lot incrémental")
    cli(INC + ["--reinitialiser", "--jusqu-a", "2017-06-30"], data, db)
    avant, wm = empreinte(conn), watermark(conn)
    batch = "test_panne_" + uuid.uuid4().hex[:6]
    ok = avec_panne(pipeline.incremental, conn, batch, dt.date(2017, 12, 31))
    erreur = requete(conn, "SELECT status, error FROM ctl.journal WHERE batch_id = %s AND etape = 'incremental'", (batch,))
    apres, wm_apres = empreinte(conn), watermark(conn)
    verifier("T5", "lot en erreur et journalisé",
             ok is False and len(erreur) == 1 and erreur[0][0] == "ERREUR" and "panne simulée" in (erreur[0][1] or ""),
             f"retour {ok}, journal {erreur}")
    verifier("T5", "données et watermark intacts (rollback du lot)", apres == avant and wm_apres == wm,
             compare(avant, apres) + f" ; watermark {wm} -> {wm_apres}")
    rc, _, _ = cli(INC + ["--jusqu-a", "2017-12-31"], data, db)        # reprise du même lot
    reprise = empreinte(conn)
    verifier("T5", "reprise du lot : même résultat que sans panne (T2)", rc == 0 and reprise == emp_lot2,
             compare(emp_lot2, reprise))
    rc2, _, _ = cli(INC, data, db)
    final = empreinte(conn)
    verifier("T5", "dernier lot : résultat identique au chargement complet", rc2 == 0 and final == ref, compare(ref, final))


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="dossier des fichiers CSV")
    ap.add_argument("--db", default=os.environ.get("OLIST_DB"), help="URL PostgreSQL (ou variable OLIST_DB)")
    ap.add_argument("--out", default=str(ETL_DIR.parent / "resultats"), help="dossier des résultats")
    a = ap.parse_args()
    if not a.db:
        sys.exit("Indiquez --db ou la variable d'environnement OLIST_DB")

    conn = psycopg2.connect(a.db.replace("+psycopg2", ""), client_encoding="utf8")
    ref = t1(conn, a.data, a.db)
    emp_lot2 = t2(conn, a.data, a.db, ref)
    t3(conn, a.data, a.db, ref)
    t4(conn, ref)
    t5(conn, a.data, a.db, ref, emp_lot2)
    conn.close()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "tests_pipeline.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["test", "verification", "observe", "resultat"], delimiter=";")
        w.writeheader()
        w.writerows(RESULTATS)
    reussis = sum(r["resultat"] == "OK" for r in RESULTATS)
    print(f"\n{reussis} vérifications réussies sur {len(RESULTATS)} -> {out / 'tests_pipeline.csv'}")
    sys.exit(0 if reussis == len(RESULTATS) else 1)


if __name__ == "__main__":
    main()
