#!/usr/bin/env python3
"""Q19 : réconciliation des volumes et des montants, de la source (CSV) à la cible (clean_final).

    python etl/reconciliation.py --data data --db postgresql://postgres:MOT_DE_PASSE@localhost:5432/olist_dw

À lancer après un chargement (complet ou incrémental terminé). Quatre contrôles :
  1. Volumes : CSV = staging, puis staging = clean_final + rejets + lignes regroupées - lignes ajoutées
  2. Montants : price, freight_value et payment_value, CSV = staging, puis staging = clean_final + rejets,
     et staging = valeurs de référence de la Partie 2
  3. Pont paiements / articles : l'écart total entre paiements et (articles + transport) est expliqué ligne par ligne
  4. Indicateurs de qualité conservés (drapeaux dq_*), comparés à l'audit de la Partie 2

Sorties : tableaux à l'écran, resultats/reconciliation_*.csv, et une ligne par table dans ctl.journal (étape « reconciliation »).
Code retour : 0 si les contrôles 1 à 3 sont tous réussis, 1 sinon.
"""
import argparse
import csv
import os
import sys
import time
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg2

ETL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ETL_DIR))
import pipeline  # noqa: E402  (pipeline.py de la Partie 3)

TOL = Decimal("0.005")                    # tolérance sur les montants : un demi-centime
NUM = r"^\s*-?[0-9]+(\.[0-9]+)?\s*$"      # texte lisible comme un nombre

AJOUTEES = {"translation": 3}             # R06 : pc_gamer, portateis_cozinha_e_preparadores_de_alimentos, non_renseigne

CIBLES = [("order_items", "price"), ("order_items", "freight_value"), ("payments", "payment_value")]
REF_PARTIE2 = {                           # sommes brutes de l'audit (Partie 2, section 11)
    ("order_items", "price"): Decimal("13591643.70"),
    ("order_items", "freight_value"): Decimal("2251909.54"),
    ("payments", "payment_value"): Decimal("16008872.12"),
}

# (table, colonne, valeur de l'audit de la Partie 2 ou None)
DRAPEAUX = [
    ("orders", "dq_sans_article", 775),
    ("orders", "dq_ecart_paiement", 303),
    ("orders", "dq_livree_sans_date", 8),
    ("orders", "dq_date_sans_livraison", 6),
    ("payments", "dq_installments_corrigees", 2),
    ("orders", "dq_chronologie_incoherente", None),
    ("payments", "dq_sequence_discontinue", None),
    ("reviews", "dq_avant_achat", None),
]


# ---------------------------------------------------------------- outils

def requete(conn, sql, params=()):
    with conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def existe(conn, table):
    return requete(conn, "SELECT to_regclass(%s)", (table,))[0][0] is not None


def expr_num(expression):
    """Expression SQL qui lit un texte comme un nombre (NULL si illisible)."""
    return f"CASE WHEN {expression} ~ '{NUM}' THEN btrim({expression})::numeric END"


def aff(x):
    if isinstance(x, Decimal):
        return f"{x:,.2f}".replace(",", " ").replace(".", ",")
    return str(x)


def fr(x):
    return f"{x:.2f}".replace(".", ",") if isinstance(x, Decimal) else x


def afficher(titre, entetes, lignes):
    print(f"\n{titre}")
    cellules = [[aff(c) for c in ligne] for ligne in lignes]
    largeurs = [max(len(str(c)) for c in col) for col in zip(entetes, *cellules)]
    print("  " + "  ".join(str(e).ljust(w) for e, w in zip(entetes, largeurs)))
    print("  " + "  ".join("-" * w for w in largeurs))
    for ligne in cellules:
        print("  " + "  ".join(c.rjust(w) if i else c.ljust(w) for i, (c, w) in enumerate(zip(ligne, largeurs))))


def ecrire(dossier, nom, entetes, lignes):
    with open(dossier / nom, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(entetes)
        w.writerows([[fr(c) for c in ligne] for ligne in lignes])


def sommes_csv(path, colonnes):
    totaux = {c: Decimal(0) for c in colonnes}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            for c in colonnes:
                try:
                    totaux[c] += Decimal((row[c] or "").strip())
                except InvalidOperation:
                    pass
    return totaux


# ---------------------------------------------------------------- 1. volumes

def volumes(conn, data):
    rejets = dict(requete(conn, "SELECT table_name, count(*) FROM clean_final.rejets GROUP BY 1"))
    lignes = []
    for table in pipeline.FILES:
        path = Path(data) / f"{pipeline.FILES[table]}.csv"
        n_csv = pipeline.inspect(path, list(pipeline.DICT[table]))
        n_stg = requete(conn, f"SELECT count(*) FROM staging.{table}")[0][0]
        n_cln = requete(conn, f"SELECT count(*) FROM clean_final.{table}")[0][0] if existe(conn, f"clean_final.{table}") else 0
        n_rej = rejets.get(table, 0)
        n_reg = 0
        if table == "geolocation":      # R04 : points GPS regroupés en une ligne par préfixe
            n_reg = requete(conn, "SELECT coalesce(sum(nb_points), 0) - count(*) FROM clean_final.geolocation")[0][0]
        n_ajo = AJOUTEES.get(table, 0)
        attendu = n_stg - n_rej - n_reg + n_ajo
        ecart = n_cln - attendu
        ok = n_csv == n_stg and ecart == 0
        lignes.append((table, n_csv, n_stg, n_rej, n_reg, n_ajo, n_cln, attendu, ecart, "OK" if ok else "ECART"))
    return lignes


# ---------------------------------------------------------------- 2. montants

def montants(conn, data):
    csv_totaux = {}
    for table in ("order_items", "payments"):
        colonnes = [c for t, c in CIBLES if t == table]
        csv_totaux[table] = sommes_csv(Path(data) / f"{pipeline.FILES[table]}.csv", colonnes)
    lignes = []
    for table, col in CIBLES:
        s_csv = csv_totaux[table][col]
        s_stg = Decimal(requete(conn, f"SELECT coalesce(sum({expr_num(col)}), 0) FROM staging.{table}")[0][0])
        s_cln = Decimal(requete(conn, f"SELECT coalesce(sum({col}), 0) FROM clean_final.{table}")[0][0])
        source_rejet = expr_num(f"(ligne->>'{col}')")
        s_rej = Decimal(requete(conn, f"""SELECT coalesce(sum({source_rejet}), 0) FROM clean_final.rejets
                                          WHERE table_name = '{table}'""")[0][0])
        ref = REF_PARTIE2[(table, col)]
        ecart = s_stg - s_cln - s_rej
        problemes = []
        if abs(s_csv - s_stg) > TOL:
            problemes.append("CSV <> staging")
        if abs(ecart) > TOL:
            problemes.append("staging <> clean_final + rejets")
        if abs(s_stg - ref) > TOL:
            problemes.append("staging <> Partie 2")
        lignes.append((f"{table}.{col}", s_csv, s_stg, s_cln, s_rej, ecart, ref,
                       "OK" if not problemes else "ECART : " + ", ".join(problemes)))
    return lignes


# ---------------------------------------------------------------- 3. pont paiements / articles

def pont(conn):
    p, a, complet, pay_sans_art, art_sans_pay = (Decimal(x) for x in requete(conn, """
        WITH i AS (SELECT order_id, sum(price + freight_value) AS t FROM clean_final.order_items GROUP BY 1),
             p AS (SELECT order_id, sum(payment_value) AS t FROM clean_final.payments GROUP BY 1)
        SELECT coalesce(sum(p.t), 0), coalesce(sum(i.t), 0),
               coalesce(sum(p.t - i.t) FILTER (WHERE p.order_id IS NOT NULL AND i.order_id IS NOT NULL), 0),
               coalesce(sum(p.t) FILTER (WHERE i.order_id IS NULL), 0),
               coalesce(sum(i.t) FILTER (WHERE p.order_id IS NULL), 0)
        FROM i FULL JOIN p USING (order_id)""")[0])
    total = p - a
    somme = complet + pay_sans_art - art_sans_pay
    ok = abs(total - somme) <= Decimal("0.01")
    lignes = [
        ("Total des paiements (clean_final.payments)", p),
        ("Total articles + transport (clean_final.order_items)", a),
        ("Écart total : paiements - (articles + transport)", total),
        ("  dont commandes avec articles et paiements (intérêts de mensualités ?)", complet),
        ("  dont paiements de commandes sans article", pay_sans_art),
        ("  moins articles de commandes sans paiement", art_sans_pay),
        ("Somme des trois composantes", somme),
        ("Écart non expliqué", total - somme),
    ]
    return lignes, ok


# ---------------------------------------------------------------- 4. indicateurs de qualité

def drapeaux(conn):
    lignes = []
    for table, col, ref in DRAPEAUX:
        n = requete(conn, f"SELECT coalesce(sum({col}), 0)::bigint FROM clean_final.{table}")[0][0]
        if ref is None:
            lignes.append((f"{table}.{col}", n, "-", "-"))
        else:
            lignes.append((f"{table}.{col}", n, ref, "OK" if n == ref else "A EXPLIQUER"))
    return lignes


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
    if not existe(conn, "clean_final.rejets"):
        sys.exit("clean_final est vide : lancez d'abord le pipeline (python etl/pipeline.py ...)")
    batch = "reco_" + time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6]
    debut = time.time()

    vol = volumes(conn, a.data)
    mnt = montants(conn, a.data)
    lig_pont, pont_ok = pont(conn)
    flags = drapeaux(conn)

    afficher("1. Volumes : source -> staging -> clean_final",
             ["table", "CSV", "staging", "rejets", "regroupées", "ajoutées", "clean_final", "attendu", "écart", "résultat"], vol)
    afficher("2. Montants (BRL)",
             ["colonne", "CSV", "staging", "clean_final", "rejets", "écart", "réf. Partie 2", "résultat"], mnt)
    afficher("3. Pont paiements / articles (BRL, clean_final)", ["élément", "montant"], lig_pont)
    print(f"  résultat : {'OK' if pont_ok else 'ECART'}")
    afficher("4. Indicateurs de qualité conservés (drapeaux)", ["indicateur", "valeur", "réf. Partie 2", "résultat"], flags)

    dossier = Path(a.out)
    dossier.mkdir(parents=True, exist_ok=True)
    ecrire(dossier, "reconciliation_volumes.csv",
           ["table", "lignes_csv", "lignes_staging", "rejets", "regroupees", "ajoutees", "lignes_clean_final", "attendu", "ecart", "resultat"], vol)
    ecrire(dossier, "reconciliation_montants.csv",
           ["colonne", "somme_csv", "somme_staging", "somme_clean_final", "somme_rejets", "ecart", "reference_partie2", "resultat"], mnt)
    ecrire(dossier, "reconciliation_pont.csv", ["element", "montant"], lig_pont)
    ecrire(dossier, "reconciliation_indicateurs.csv", ["indicateur", "valeur", "reference_partie2", "resultat"], flags)

    # journalisation : une ligne par table, puis le total de l'étape
    ecarts = 0
    for table, n_csv, n_stg, n_rej, n_reg, n_ajo, n_cln, attendu, ecart, res in vol:
        ecarts += res != "OK"
        pipeline.journal(conn, batch, "reconciliation", "OK" if res == "OK" else "ERREUR", table, n_stg, n_cln,
                         None if res == "OK" else f"écart de {ecart} ligne(s) (CSV {n_csv}, staging {n_stg})")
    ecarts += sum(not r[-1] == "OK" for r in mnt) + (not pont_ok)
    pipeline.journal(conn, batch, "reconciliation", "OK" if ecarts == 0 else "ERREUR",
                     error=None if ecarts == 0 else f"{ecarts} contrôle(s) en écart", duration=round(time.time() - debut, 2))
    conn.close()

    print(f"\nRéconciliation {'réussie' if ecarts == 0 else 'EN ECART : ' + str(ecarts) + ' contrôle(s)'}"
          f" -> {dossier}")
    sys.exit(0 if ecarts == 0 else 1)


if __name__ == "__main__":
    main()
