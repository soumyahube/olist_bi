#!/usr/bin/env python3
"""Q26 / Q28 : exécute sql/03_dw/06_validation.sql et met à jour resultats/validation_dw.csv.

    python etl/valider_dw.py --db postgresql://postgres:MOT_DE_PASSE@localhost:5432/olist_dw

Les lignes Q26 et Q28 du fichier sont remplacées à chaque exécution ; les autres (Q21 à Q24, Q25...) sont conservées.
Code retour : 0 si tous les contrôles sont OK, 1 sinon.
"""
import argparse
import csv
import os
import re
import sys
from pathlib import Path

import psycopg2

ETL_DIR = Path(__file__).resolve().parent
SQL_DW = ETL_DIR.parent / "sql" / "03_dw"
SQLS = [SQL_DW / "06_validation.sql", SQL_DW / "08_validation_scd.sql"]
TESTS = {"Q25", "Q26", "Q28"}


def virgule(texte):
    """Format des autres lignes du fichier : décimale à la virgule (13591643.70 -> 13591643,70)."""
    return re.sub(r"(?<=\d)\.(?=\d)", ",", texte)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("OLIST_DB"), help="URL PostgreSQL (ou variable OLIST_DB)")
    ap.add_argument("--out", default=str(ETL_DIR.parent / "resultats"), help="dossier des résultats")
    a = ap.parse_args()
    if not a.db:
        sys.exit("Indiquez --db ou la variable d'environnement OLIST_DB")

    conn = psycopg2.connect(a.db.replace("+psycopg2", ""), client_encoding="utf8")
    nouvelles = []
    with conn, conn.cursor() as cur:          # Docker n'alloue que 64 Mo de mémoire partagée : pas de workers parallèles
        cur.execute("SET max_parallel_workers_per_gather = 0")
    for script in SQLS:                       # une transaction par script
        with conn, conn.cursor() as cur:
            cur.execute(script.read_text(encoding="utf-8"))
            nouvelles += [(t, v, virgule(o), r) for t, v, o, r in cur.fetchall()]
    conn.close()

    fichier = Path(a.out) / "validation_dw.csv"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    anciennes = []
    if fichier.exists():
        with open(fichier, encoding="utf-8-sig", newline="") as f:
            lecteur = csv.reader(f, delimiter=";")
            next(lecteur, None)
            anciennes = [r for r in lecteur if r and r[0] not in TESTS]
    lignes = sorted(anciennes + [list(r) for r in nouvelles], key=lambda r: r[0])   # tri stable par test
    with open(fichier, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["test", "verification", "observe", "resultat"])
        w.writerows(lignes)

    for t, v, o, r in nouvelles:
        print(f"  [{r:5s}] {t}  {v} : {o}")
    echecs = sum(r != "OK" for *_, r in nouvelles)
    print(f"\n{len(nouvelles) - echecs} contrôles réussis sur {len(nouvelles)} -> {fichier}")
    sys.exit(0 if echecs == 0 else 1)


if __name__ == "__main__":
    main()