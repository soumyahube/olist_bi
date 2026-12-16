#!/usr/bin/env python3
"""
Projet n°2 BI - Olist - Partie 2 : audit, exploration et qualité des données (Q6 à Q13)

Usage :
    # PostgreSQL (recommandé, cohérent avec la Partie 1)
    python audit_olist.py --data ./csv --out ./resultats \
        --db postgresql+psycopg2://postgres:MOT_DE_PASSE@localhost:5432/olist_dw

    # Test rapide sans serveur (SQLite)
    python audit_olist.py --data ./csv --out ./resultats --db sqlite:///olist_test.db

Ce que fait le script :
    Q6   charge les 9 CSV dans la zone de staging (tout en texte, brut) + grain de chaque table
    Q7   génère le dictionnaire des données (clés primaires, étrangères, composites)
    Q8   intégrité référentielle, valeurs manquantes, doublons
    Q9   customer_id vs customer_unique_id
    Q10  cohérence des dates, prix, frais de transport, paiements
    Q11  démonstration de la multiplication des lignes lors des jointures
    Q12  nettoyage : codes postaux, villes, catégories (schéma clean + rejets)
    Q13  rapport qualité avant / après (complétude, unicité, validité, cohérence)

Sorties dans --out : audit_resultats.xlsx (une feuille par résultat), CSV principaux,
rejets_*.csv et figures/*.png.
"""
import argparse
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

from olist_meta import (FILES, GRAIN, CANDIDATES, PK, FKS, DATE_COLS, NUM_COLS, REQUIRED, STATES_BR,
                        ORDER_STATUS, PAYMENT_TYPES, MANUAL_TRANSLATION, DICT)

RES = {}   # nom de feuille -> DataFrame (tout ce qui part dans l'Excel)


def pct(a, b):
    return round(100.0 * a / b, 2) if b else 0.0


def section(title):
    print("\n" + "=" * 78 + f"\n{title}\n" + "=" * 78)


# ------------------------------------------------------------------ utilitaires texte
MOJIBAKE = {"ã£": "a", "ã¡": "a", "ã¢": "a", "ã©": "e", "ãª": "e", "ã­": "i", "ã³": "o",
            "ã´": "o", "ãµ": "o", "ãº": "u", "ã§": "c", "ã¼": "u"}


def norm_text(s):
    """minuscules, sans accents, sans ponctuation parasite, espaces uniques."""
    if pd.isna(s):
        return np.nan
    s = str(s).strip().lower()
    for bad, good in MOJIBAKE.items():          # encodages cassés (ex. « sã£o paulo »)
        s = s.replace(bad, good)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9' \-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s or np.nan


def zip5(s):
    s = s.astype("string").str.strip()
    return s.str.zfill(5).where(s.notna())


def strip_all(df):
    df = df.copy()
    for c in df.columns:
        df[c] = df[c].astype("string").str.strip()
        df.loc[df[c] == "", c] = pd.NA
    return df


# ------------------------------------------------------------------ typage
def typed(raw):
    """Convertit les colonnes dates / numériques (erreurs -> NaN/NaT)."""
    out = {}
    for t, df in raw.items():
        d = df.copy()
        for c in DATE_COLS.get(t, []):
            if c in d.columns:
                d[c] = pd.to_datetime(d[c], errors="coerce")
        for c in NUM_COLS.get(t, []):
            if c in d.columns:
                d[c] = pd.to_numeric(d[c], errors="coerce").astype("float64")
        out[t] = d
    return out


# ------------------------------------------------------------------ base de données
class Db:
    def __init__(self, url):
        self.url = url
        self.engine = create_engine(url)
        self.pg = url.startswith("postgres")
        if self.pg:
            with self.engine.begin() as c:
                for s in ("staging", "clean"):
                    c.execute(text(f"CREATE SCHEMA IF NOT EXISTS {s}"))

    def write(self, df, name, layer):
        kw = dict(if_exists="replace", index=False, chunksize=20000)
        if self.pg:
            df.to_sql(name, self.engine, schema=layer, method="multi", **kw)
        else:
            prefix = {"staging": "stg_", "clean": "cln_"}[layer]
            df.to_sql(prefix + name, self.engine, **kw)

    def count(self, name, layer):
        tbl = f"{layer}.{name}" if self.pg else {"staging": "stg_", "clean": "cln_"}[layer] + name
        with self.engine.connect() as c:
            return c.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar()


# ================================================================== Q6
def q6_staging(data_dir, db):
    section("Q6 - Import dans la zone de staging et grain de chaque table")
    raw, rows = {}, []
    for t, f in FILES.items():
        p = Path(data_dir) / f"{f}.csv"
        if not p.exists():
            sys.exit(f"Fichier introuvable : {p}")
        t0 = time.time()
        df = pd.read_csv(p, dtype=str, keep_default_na=False, na_values=[""], encoding="utf-8-sig")
        raw[t] = df
        stg = df.copy()
        stg["_source_file"] = p.name
        stg["_loaded_at"] = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
        stg["_row_num"] = np.arange(1, len(stg) + 1)
        db.write(stg, t, "staging")
        n_db = db.count(t, "staging")
        rows.append({"table": t, "fichier": p.name, "taille_Mo": round(p.stat().st_size / 1e6, 2),
                     "lignes_csv": len(df), "lignes_staging": n_db,
                     "reconciliation": "OK" if n_db == len(df) else "ECART",
                     "colonnes": df.shape[1], "duree_s": round(time.time() - t0, 1)})
        print(f"  {t:12s} {len(df):>9,} lignes  -> staging ({n_db:,})")
    RES["Q6_import_staging"] = pd.DataFrame(rows)

    g = []
    for t, cands in CANDIDATES.items():
        df = raw[t]
        for cols in cands:
            n = len(df)
            distinct = len(df[cols].drop_duplicates())
            g.append({"table": t, "cle_candidate": " + ".join(cols), "lignes": n, "valeurs_distinctes": distinct,
                      "lignes_en_double": n - distinct, "unique": "OUI" if distinct == n else "NON"})
    RES["Q6_cles_candidates"] = pd.DataFrame(g)
    RES["Q6_grain"] = pd.DataFrame([{"table": t, "grain": GRAIN[t][0],
                                     "cle_du_grain": " + ".join(GRAIN[t][1]) if GRAIN[t][1] else "aucune (non unique)"}
                                    for t in FILES])
    print(RES["Q6_cles_candidates"].to_string(index=False))
    return raw


# ================================================================== Q7
def role(t, c):
    r = []
    pk = PK[t]
    if c in pk:
        r.append("PK" if len(pk) == 1 else f"PK composite ({pk.index(c) + 1}/{len(pk)})")
    for ch, cc, pa, pc, kind in FKS:
        if ch == t and cc == c:
            r.append(f"FK {'(souple) ' if kind == 'souple' else ''}-> {pa}.{pc}")
    if t == "customers" and c == "customer_unique_id":
        r.append("clé d'analyse client")
    return " ; ".join(r)


def q7_dictionary(raw, T):
    section("Q7 - Dictionnaire des données")
    rows = []
    for t, df in raw.items():
        for c in df.columns:
            tp, desc = DICT[t].get(c, ("", ""))
            s = T[t][c]
            nn = int(df[c].notna().sum())
            ex = df[c].dropna().iloc[0] if nn else ""
            mn = mx = ""
            if c in DATE_COLS.get(t, []) or c in NUM_COLS.get(t, []):
                mn, mx = s.min(), s.max()
            rows.append({"table": t, "colonne": c, "type": tp, "description": desc, "rôle": role(t, c),
                         "non_nuls": nn, "manquants_%": pct(len(df) - nn, len(df)),
                         "distincts": int(df[c].nunique()), "exemple": str(ex)[:40], "min": mn, "max": mx})
    d = pd.DataFrame(rows)
    RES["Q7_dictionnaire"] = d
    print(f"  {len(d)} colonnes documentées")
    return d


# ================================================================== Q8
def q8_integrity(raw):
    section("Q8 - Intégrité référentielle, manquants, doublons")
    rows = []
    for ch, cc, pa, pc, kind in FKS:
        child, parent = raw[ch][cc].dropna(), set(raw[pa][pc].dropna())
        orphan = ~child.isin(parent)
        rows.append({"relation": f"{ch}.{cc} -> {pa}.{pc}", "type": kind, "lignes_enfant": len(child),
                     "valeurs_distinctes": child.nunique(), "lignes_orphelines": int(orphan.sum()),
                     "valeurs_orphelines": child[orphan].nunique(), "orphelines_%": pct(orphan.sum(), len(child))})
    fk = pd.DataFrame(rows)
    RES["Q8_integrite_FK"] = fk
    print(fk.to_string(index=False))

    # sens inverse : parents sans enfants
    o, i, p, r = raw["orders"]["order_id"], raw["order_items"]["order_id"], raw["payments"]["order_id"], raw["reviews"]["order_id"]
    inv = [
        ("commandes sans article", int((~o.isin(set(i))).sum()), len(o)),
        ("commandes sans paiement", int((~o.isin(set(p))).sum()), len(o)),
        ("commandes sans évaluation", int((~o.isin(set(r))).sum()), len(o)),
        ("clients (customer_id) sans commande", int((~raw["customers"]["customer_id"].isin(set(raw["orders"]["customer_id"]))).sum()), len(raw["customers"])),
        ("produits jamais vendus", int((~raw["products"]["product_id"].isin(set(raw["order_items"]["product_id"]))).sum()), len(raw["products"])),
        ("vendeurs sans vente", int((~raw["sellers"]["seller_id"].isin(set(raw["order_items"]["seller_id"]))).sum()), len(raw["sellers"])),
    ]
    RES["Q8_parents_sans_enfant"] = pd.DataFrame([{"contrôle": a, "nombre": b, "sur": c, "%": pct(b, c)} for a, b, c in inv])

    # statuts des commandes sans article
    no_items = raw["orders"][~o.isin(set(i))]
    RES["Q8_cmd_sans_article_par_statut"] = no_items["order_status"].value_counts(dropna=False).rename_axis("statut").reset_index(name="commandes")

    # valeurs manquantes
    m = []
    for t, df in raw.items():
        for c in df.columns:
            n = int(df[c].isna().sum())
            m.append({"table": t, "colonne": c, "manquants": n, "total": len(df), "manquants_%": pct(n, len(df))})
    miss = pd.DataFrame(m)
    RES["Q8_valeurs_manquantes"] = miss
    print("\nColonnes avec valeurs manquantes :")
    print(miss[miss.manquants > 0].sort_values("manquants_%", ascending=False).to_string(index=False))

    # doublons
    d = []
    for t, df in raw.items():
        key = GRAIN[t][1] or ["geolocation_zip_code_prefix"]
        d.append({"table": t, "lignes": len(df), "lignes_100%_identiques": int(df.duplicated().sum()),
                  "clé_testée": " + ".join(key), "doublons_sur_clé": int(df.duplicated(key).sum())})
    d = pd.DataFrame(d)
    RES["Q8_doublons"] = d
    print("\nDoublons :")
    print(d.to_string(index=False))

    rv = raw["reviews"]
    vc = rv["review_id"].value_counts()
    oc = rv["order_id"].value_counts()
    RES["Q8_doublons_reviews"] = pd.DataFrame([
        {"mesure": "review_id apparaissant plusieurs fois", "valeur": int((vc > 1).sum())},
        {"mesure": "lignes concernées par ces review_id", "valeur": int(vc[vc > 1].sum())},
        {"mesure": "commandes ayant plusieurs évaluations", "valeur": int((oc > 1).sum())},
        {"mesure": "commandes distinctes évaluées", "valeur": int(oc.shape[0])},
    ])
    return fk, miss


# ================================================================== Q9
def q9_customer_keys(raw):
    section("Q9 - customer_id vs customer_unique_id")
    c, o = raw["customers"], raw["orders"]
    per_unique = c.groupby("customer_unique_id")["customer_id"].nunique()
    oc = o.merge(c[["customer_id", "customer_unique_id"]], on="customer_id", how="left")
    orders_per_unique = oc.groupby("customer_unique_id")["order_id"].nunique()
    orders_per_cid = o.groupby("customer_id")["order_id"].nunique()
    n_unique = c["customer_unique_id"].nunique()
    res = pd.DataFrame([
        {"mesure": "lignes dans customers", "valeur": len(c)},
        {"mesure": "customer_id distincts", "valeur": c["customer_id"].nunique()},
        {"mesure": "customer_unique_id distincts (personnes)", "valeur": n_unique},
        {"mesure": "personnes ayant plusieurs customer_id", "valeur": int((per_unique > 1).sum())},
        {"mesure": "nombre maximal de customer_id pour une personne", "valeur": int(per_unique.max())},
        {"mesure": "commandes par customer_id (maximum)", "valeur": int(orders_per_cid.max())},
        {"mesure": "clients avec >= 2 commandes selon customer_id", "valeur": int((orders_per_cid >= 2).sum())},
        {"mesure": "taux de réachat selon customer_id (%)", "valeur": pct((orders_per_cid >= 2).sum(), len(orders_per_cid))},
        {"mesure": "clients avec >= 2 commandes selon customer_unique_id", "valeur": int((orders_per_unique >= 2).sum())},
        {"mesure": "taux de réachat selon customer_unique_id (%)", "valeur": pct((orders_per_unique >= 2).sum(), len(orders_per_unique))},
    ])
    RES["Q9_cles_client"] = res
    print(res.to_string(index=False))
    RES["Q9_distribution_commandes"] = (orders_per_unique.value_counts().sort_index()
                                        .rename_axis("commandes_par_personne").reset_index(name="personnes"))
    # exemple de personne avec plusieurs customer_id
    ex = per_unique[per_unique > 1].index[:3]
    RES["Q9_exemples"] = (c[c["customer_unique_id"].isin(ex)]
                          .merge(o[["customer_id", "order_id", "order_purchase_timestamp"]], on="customer_id", how="left")
                          .sort_values(["customer_unique_id", "order_purchase_timestamp"]))
    return res


# ================================================================== Q10
def q10_consistency(T):
    section("Q10 - Cohérence des dates, prix, frais de transport, paiements")
    o, it, pay, rv, pr = T["orders"], T["order_items"], T["payments"], T["reviews"], T["products"]
    ck = []

    def add(famille, nom, mask, base):
        ck.append({"famille": famille, "contrôle": nom, "anomalies": int(mask.sum()), "lignes_testées": int(base),
                   "anomalies_%": pct(mask.sum(), base)})

    # formats de dates invalides (valeur présente mais non convertible) : calculés par l'appelant
    P, A, C, D, E = (o[c] for c in DATE_COLS["orders"])
    add("Dates", "approbation avant l'achat", A < P, A.notna().sum())
    add("Dates", "remise transporteur avant l'approbation", C < A, (C.notna() & A.notna()).sum())
    add("Dates", "remise transporteur avant l'achat", C < P, (C.notna()).sum())
    add("Dates", "livraison client avant la remise transporteur", D < C, (D.notna() & C.notna()).sum())
    add("Dates", "livraison client avant l'achat", D < P, D.notna().sum())
    add("Dates", "date estimée avant l'achat", E < P, E.notna().sum())
    dl = o["order_status"] == "delivered"
    add("Dates", "statut delivered sans date de livraison client", dl & D.isna(), dl.sum())
    add("Dates", "statut delivered sans date de remise transporteur", dl & C.isna(), dl.sum())
    add("Dates", "statut delivered sans date d'approbation", dl & A.isna(), dl.sum())
    add("Dates", "date de livraison client présente mais statut non livré", (~dl) & D.notna(), (~dl).sum())
    m = it.merge(o[["order_id", "order_purchase_timestamp"]], on="order_id", how="left")
    add("Dates", "date limite d'expédition avant l'achat", m["shipping_limit_date"] < m["order_purchase_timestamp"], len(m))
    r = rv.merge(o[["order_id", "order_purchase_timestamp"]], on="order_id", how="left")
    add("Dates", "évaluation créée avant l'achat", r["review_creation_date"] < r["order_purchase_timestamp"], len(r))
    add("Dates", "réponse à l'évaluation avant sa création", rv["review_answer_timestamp"] < rv["review_creation_date"], len(rv))

    add("Prix", "price <= 0", it["price"] <= 0, len(it))
    add("Prix", "price manquant", it["price"].isna(), len(it))
    q1, q3 = it["price"].quantile([.25, .75])
    add("Prix", f"price extrême (> Q3 + 3*IQR = {q3 + 3 * (q3 - q1):.0f})", it["price"] > q3 + 3 * (q3 - q1), len(it))
    add("Transport", "freight_value < 0", it["freight_value"] < 0, len(it))
    add("Transport", "freight_value = 0 (livraison gratuite ?)", it["freight_value"] == 0, len(it))
    add("Transport", "freight_value > price", it["freight_value"] > it["price"], len(it))
    add("Paiements", "payment_value <= 0", pay["payment_value"] <= 0, len(pay))
    add("Paiements", "payment_installments < 1", pay["payment_installments"] < 1, len(pay))
    add("Paiements", "payment_type hors liste (ex. not_defined)", ~pay["payment_type"].isin(PAYMENT_TYPES), len(pay))
    add("Paiements", "mensualités > 1 hors carte de crédit", (pay["payment_installments"] > 1) & (pay["payment_type"] != "credit_card"), len(pay))
    cnt = pay.groupby("order_id")["payment_sequential"].agg(["count", "max"])
    add("Paiements", "séquences non continues (max != nombre de séquences)", cnt["count"] != cnt["max"], len(cnt))
    add("Autres", "review_score hors 1..5", ~rv["review_score"].between(1, 5), len(rv))
    add("Autres", "produit sans poids ou poids = 0", pr["product_weight_g"].isna() | (pr["product_weight_g"] == 0), len(pr))
    g = T["geolocation"]
    add("Autres", "coordonnées hors du Brésil (lat -34..6 ; lng -74..-34)",
        ~(g["geolocation_lat"].between(-34, 6) & g["geolocation_lng"].between(-74, -34)), len(g))
    for t, col in (("customers", "customer_state"), ("sellers", "seller_state"), ("geolocation", "geolocation_state")):
        add("Autres", f"{t}.{col} hors des 27 UF", ~T[t][col].isin(STATES_BR), len(T[t]))
    for t, col in (("customers", "customer_zip_code_prefix"), ("sellers", "seller_zip_code_prefix"),
                   ("geolocation", "geolocation_zip_code_prefix")):
        add("Autres", f"{t}.{col} de longueur != 5 (zéros de tête perdus)", T[t][col].astype("string").str.len() != 5, len(T[t]))
    chk = pd.DataFrame(ck)
    RES["Q10_controles"] = chk
    print(chk.to_string(index=False))

    # plages de dates
    rng = []
    for t, cols in DATE_COLS.items():
        for c in cols:
            rng.append({"table": t, "colonne": c, "min": T[t][c].min(), "max": T[t][c].max()})
    RES["Q10_plages_dates"] = pd.DataFrame(rng)

    # statistiques prix / transport
    RES["Q10_stats_prix_transport"] = it[["price", "freight_value"]].describe(percentiles=[.5, .9, .99]).round(2).reset_index()

    # rapprochement paiements / articles au grain commande
    items_o = it.groupby("order_id").agg(articles=("price", "sum"), transport=("freight_value", "sum"))
    items_o["articles_transport"] = items_o["articles"] + items_o["transport"]
    pay_o = pay.groupby("order_id").agg(paiements=("payment_value", "sum"), nb_seq=("payment_sequential", "count"))
    rec = items_o.join(pay_o, how="outer")
    rec["ecart"] = (rec["paiements"] - rec["articles_transport"]).round(2)
    both = rec.dropna(subset=["paiements", "articles_transport"])
    mism = both[both["ecart"].abs() > 0.01]
    RES["Q10_rapprochement_commande"] = pd.DataFrame([
        {"mesure": "commandes avec articles et paiements", "valeur": len(both)},
        {"mesure": "écart absolu <= 0,01 BRL", "valeur": len(both) - len(mism)},
        {"mesure": "écart absolu > 0,01 BRL", "valeur": len(mism)},
        {"mesure": "dont paiements > articles+transport (intérêts de mensualités ?)", "valeur": int((mism["ecart"] > 0).sum())},
        {"mesure": "dont paiements < articles+transport", "valeur": int((mism["ecart"] < 0).sum())},
        {"mesure": "commandes avec articles mais sans paiement", "valeur": int(rec["paiements"].isna().sum())},
        {"mesure": "commandes avec paiement mais sans article", "valeur": int(rec["articles_transport"].isna().sum())},
        {"mesure": "somme des paiements (BRL)", "valeur": round(float(both["paiements"].sum()), 2)},
        {"mesure": "somme articles + transport (BRL)", "valeur": round(float(both["articles_transport"].sum()), 2)},
    ])
    RES["Q10_ecarts_top20"] = mism.reindex(mism["ecart"].abs().sort_values(ascending=False).index).head(20).reset_index()
    return chk


def q10_date_formats(raw):
    rows = []
    for t, cols in DATE_COLS.items():
        for c in cols:
            s = raw[t][c]
            parsed = pd.to_datetime(s, errors="coerce")
            rows.append({"table": t, "colonne": c, "valeurs_non_convertibles": int((s.notna() & parsed.isna()).sum())})
    for t, cols in NUM_COLS.items():
        for c in cols:
            s = raw[t][c]
            parsed = pd.to_numeric(s, errors="coerce")
            rows.append({"table": t, "colonne": c, "valeurs_non_convertibles": int((s.notna() & parsed.isna()).sum())})
    RES["Q10_formats_invalides"] = pd.DataFrame(rows)


# ================================================================== Q11
def q11_join_explosion(T):
    section("Q11 - Multiplication des lignes lors des jointures")
    o, it, pay, rv = T["orders"], T["order_items"], T["payments"], T["reviews"]
    n_o = len(o)
    steps = [("orders", o[["order_id"]].copy())]
    m = o[["order_id"]].merge(it[["order_id", "order_item_id", "price", "freight_value"]], on="order_id", how="left")
    steps.append(("+ order_items", m))
    m = m.merge(pay[["order_id", "payment_sequential", "payment_value"]], on="order_id", how="left")
    steps.append(("+ payments", m))
    m = m.merge(rv[["order_id", "review_id", "review_score"]], on="order_id", how="left")
    steps.append(("+ reviews", m))
    rows = [{"étape": n, "lignes": len(d), "facteur_vs_orders": round(len(d) / n_o, 3)} for n, d in steps]
    RES["Q11_lignes_apres_jointures"] = pd.DataFrame(rows)

    true_price, true_freight, true_pay = it["price"].sum(), it["freight_value"].sum(), pay["payment_value"].sum()
    naive = m
    RES["Q11_montants_naif_vs_correct"] = pd.DataFrame([
        {"montant": "Somme price", "correct (grain d'origine)": round(true_price, 2), "jointure naïve": round(naive["price"].sum(), 2)},
        {"montant": "Somme freight_value", "correct (grain d'origine)": round(true_freight, 2), "jointure naïve": round(naive["freight_value"].sum(), 2)},
        {"montant": "Somme payment_value", "correct (grain d'origine)": round(true_pay, 2), "jointure naïve": round(naive["payment_value"].sum(), 2)},
    ]).assign(surestimation_pct=lambda d: ((d["jointure naïve"] / d["correct (grain d'origine)"] - 1) * 100).round(2))

    ni, npay, nrv = it.groupby("order_id").size(), pay.groupby("order_id").size(), rv.groupby("order_id").size()
    RES["Q11_cardinalites_par_commande"] = pd.DataFrame([
        {"relation": "articles par commande", "commandes_avec_1": int((ni == 1).sum()), "commandes_avec_plus_de_1": int((ni > 1).sum()), "maximum": int(ni.max())},
        {"relation": "paiements par commande", "commandes_avec_1": int((npay == 1).sum()), "commandes_avec_plus_de_1": int((npay > 1).sum()), "maximum": int(npay.max())},
        {"relation": "évaluations par commande", "commandes_avec_1": int((nrv == 1).sum()), "commandes_avec_plus_de_1": int((nrv > 1).sum()), "maximum": int(nrv.max())},
    ])
    # correction : agréger au grain commande avant de joindre
    a = it.groupby("order_id").agg(gmv=("price", "sum"), transport=("freight_value", "sum"), nb_articles=("order_item_id", "count"))
    p = pay.groupby("order_id").agg(paiements=("payment_value", "sum"))
    r = (rv.sort_values("review_answer_timestamp").groupby("order_id").agg(score=("review_score", "last")))
    ok = o[["order_id"]].merge(a, on="order_id", how="left").merge(p, on="order_id", how="left").merge(r, on="order_id", how="left")
    RES["Q11_correction"] = pd.DataFrame([
        {"mesure": "lignes après agrégation au grain commande", "valeur": len(ok)},
        {"mesure": "lignes de orders", "valeur": n_o},
        {"mesure": "somme gmv", "valeur": round(ok["gmv"].sum(), 2)},
        {"mesure": "somme transport", "valeur": round(ok["transport"].sum(), 2)},
        {"mesure": "somme paiements", "valeur": round(ok["paiements"].sum(), 2)},
    ])
    print(RES["Q11_lignes_apres_jointures"].to_string(index=False))
    print(RES["Q11_montants_naif_vs_correct"].to_string(index=False))
    return RES["Q11_lignes_apres_jointures"]


# ================================================================== Q12
def q12_clean(raw, rejets):
    section("Q12 - Nettoyage : codes postaux, villes, catégories")
    S = {t: strip_all(df) for t, df in raw.items()}
    C = {}

    # --- géolocalisation : une ligne par préfixe
    g = S["geolocation"].copy()
    g["geolocation_zip_code_prefix"] = zip5(g["geolocation_zip_code_prefix"])
    g["geolocation_lat"] = pd.to_numeric(g["geolocation_lat"], errors="coerce")
    g["geolocation_lng"] = pd.to_numeric(g["geolocation_lng"], errors="coerce")
    g["city_norm"] = g["geolocation_city"].map(norm_text)
    g["geolocation_state"] = g["geolocation_state"].str.upper()
    bad = ~(g["geolocation_lat"].between(-34, 6) & g["geolocation_lng"].between(-74, -34))
    if bad.any():
        rejets.append(g[bad].assign(table="geolocation", motif="coordonnées hors du Brésil"))
    g_ok = g[~bad]
    mode = lambda s: s.mode().iloc[0] if not s.mode().empty else np.nan
    geo = (g_ok.groupby("geolocation_zip_code_prefix")
           .agg(geolocation_lat=("geolocation_lat", "median"), geolocation_lng=("geolocation_lng", "median"),
                geolocation_city=("city_norm", mode), geolocation_state=("geolocation_state", mode),
                nb_points=("geolocation_lat", "size")).reset_index())
    C["geolocation"] = geo

    top = g.groupby("geolocation_zip_code_prefix").size().sort_values(ascending=False).head(10)
    RES["Q12_geoloc_prefixes_repetes"] = top.rename_axis("prefixe").reset_index(name="lignes")
    var = (g.assign(n=g["city_norm"]).groupby("n")["geolocation_city"].agg(lambda s: sorted(set(s.dropna()))))
    multi = var[var.map(len) > 1]
    RES["Q12_variantes_de_villes"] = (multi.reset_index().rename(columns={"n": "ville_normalisée", "geolocation_city": "variantes_brutes"})
                                      .assign(nb_variantes=lambda d: d["variantes_brutes"].map(len))
                                      .sort_values("nb_variantes", ascending=False).head(30)
                                      .assign(variantes_brutes=lambda d: d["variantes_brutes"].map(lambda v: " | ".join(v[:8]))))
    res_geo = pd.DataFrame([
        {"mesure": "lignes avant", "valeur": len(raw["geolocation"])},
        {"mesure": "préfixes postaux distincts (brut, sans zéros de tête)", "valeur": raw["geolocation"]["geolocation_zip_code_prefix"].nunique()},
        {"mesure": "préfixes distincts après zfill(5)", "valeur": g["geolocation_zip_code_prefix"].nunique()},
        {"mesure": "lignes hors Brésil rejetées", "valeur": int(bad.sum())},
        {"mesure": "lignes après (une par préfixe)", "valeur": len(geo)},
        {"mesure": "nombre moyen de points par préfixe", "valeur": round(len(g) / max(g["geolocation_zip_code_prefix"].nunique(), 1), 1)},
        {"mesure": "villes distinctes avant normalisation", "valeur": raw["geolocation"]["geolocation_city"].nunique()},
        {"mesure": "villes distinctes après normalisation", "valeur": g["city_norm"].nunique()},
        {"mesure": "préfixes ayant >1 ville différente (avant arbitrage)", "valeur": int((g.groupby("geolocation_zip_code_prefix")["city_norm"].nunique() > 1).sum())},
    ])
    RES["Q12_geolocalisation"] = res_geo
    print(res_geo.to_string(index=False))

    # --- clients / vendeurs
    for t, zc, cc, sc in (("customers", "customer_zip_code_prefix", "customer_city", "customer_state"),
                          ("sellers", "seller_zip_code_prefix", "seller_city", "seller_state")):
        d = S[t].copy()
        d[zc] = zip5(d[zc])
        d[cc] = d[cc].map(norm_text)
        d[sc] = d[sc].str.upper()
        C[t] = d

    # couverture et cohérence des localisations
    geo_idx = geo.set_index("geolocation_zip_code_prefix")
    cov = []
    for t, zc, cc, sc in (("customers", "customer_zip_code_prefix", "customer_city", "customer_state"),
                          ("sellers", "seller_zip_code_prefix", "seller_city", "seller_state")):
        before = raw[t][zc].isin(set(raw["geolocation"]["geolocation_zip_code_prefix"])).mean() * 100
        after = C[t][zc].isin(set(geo.geolocation_zip_code_prefix)).mean() * 100
        d = C[t].join(geo_idx[["geolocation_city", "geolocation_state"]], on=zc, how="inner")
        cov.append({"table": t, "couverture_postale_avant_%": round(before, 2), "couverture_postale_après_%": round(after, 2),
                    "état_concordant_avec_géoloc_%": round((d[sc] == d["geolocation_state"]).mean() * 100, 2),
                    "ville_concordante_avec_géoloc_%": round((d[cc] == d["geolocation_city"]).mean() * 100, 2),
                    "villes_distinctes_avant": raw[t][cc].nunique(), "villes_distinctes_après": C[t][cc].nunique()})
    RES["Q12_couverture_localisation"] = pd.DataFrame(cov)
    print(RES["Q12_couverture_localisation"].to_string(index=False))

    # --- catégories
    tr = S["translation"].copy()
    tr["product_category_name"] = tr["product_category_name"].str.lower()
    pr = S["products"].copy()
    pr["product_category_name"] = pr["product_category_name"].str.lower()
    miss_cat = int(pr["product_category_name"].isna().sum())
    pr = pr.rename(columns={"product_name_lenght": "product_name_length",
                            "product_description_lenght": "product_description_length"})
    not_tr = sorted(set(pr["product_category_name"].dropna()) - set(tr["product_category_name"]))
    extra = pd.DataFrame([{"product_category_name": k, "product_category_name_english": v}
                          for k, v in MANUAL_TRANSLATION.items() if k not in set(tr["product_category_name"])])
    tr2 = pd.concat([tr, extra], ignore_index=True)
    pr["product_category_name"] = pr["product_category_name"].fillna("non_renseigne")
    C["products"], C["translation"] = pr, tr2
    still = sorted(set(pr["product_category_name"]) - set(tr2["product_category_name"]))
    RES["Q12_categories"] = pd.DataFrame([
        {"mesure": "produits sans catégorie (avant)", "valeur": miss_cat},
        {"mesure": "catégories distinctes dans products", "valeur": raw["products"]["product_category_name"].nunique()},
        {"mesure": "lignes dans la table de traduction", "valeur": len(raw["translation"])},
        {"mesure": "catégories sans traduction (avant)", "valeur": len(not_tr)},
        {"mesure": "liste des catégories sans traduction", "valeur": ", ".join(not_tr) or "aucune"},
        {"mesure": "catégories sans traduction (après)", "valeur": len(still)},
        {"mesure": "colonnes renommées", "valeur": "product_name_lenght -> product_name_length ; product_description_lenght -> product_description_length"},
    ])
    print(RES["Q12_categories"].to_string(index=False))

    # --- tables sans transformation de structure : espaces + doublons clés
    for t in ("order_items", "orders", "payments", "reviews"):
        C[t] = S[t].copy()
    C["orders"]["order_status"] = C["orders"]["order_status"].str.lower()
    C["payments"]["payment_type"] = C["payments"]["payment_type"].str.lower()

    # paiements : rejets et corrections
    p = C["payments"]
    v = pd.to_numeric(p["payment_value"], errors="coerce")
    bad_p = (~p["payment_type"].isin(PAYMENT_TYPES)) | (v <= 0) | v.isna()
    if bad_p.any():
        rejets.append(p[bad_p].assign(table="payments", motif="moyen not_defined ou montant <= 0"))
    p = p[~bad_p].copy()
    inst = pd.to_numeric(p["payment_installments"], errors="coerce")
    fix = inst < 1
    p.loc[fix, "payment_installments"] = "1"
    p["dq_installments_corrigees"] = fix.astype(int)
    C["payments"] = p

    # évaluations : un review_id = une ligne (la plus récente) + drapeau « dernière évaluation de la commande »
    r = C["reviews"].copy()
    r["_ans"] = pd.to_datetime(r["review_answer_timestamp"], errors="coerce")
    r = r.sort_values(["review_id", "_ans"])
    dup = r.duplicated("review_id", keep="last")
    if dup.any():
        rejets.append(r[dup].drop(columns="_ans").assign(table="reviews", motif="doublon review_id (ancienne version)"))
    r = r[~dup].copy()
    r = r.sort_values(["order_id", "_ans"])
    r["is_latest_review_of_order"] = (~r.duplicated("order_id", keep="last")).astype(int)
    C["reviews"] = r.drop(columns="_ans")

    # commandes : drapeaux de cohérence (lignes conservées)
    od = typed({"orders": C["orders"]})["orders"]
    P, A, Cc, D, E = (od[c] for c in DATE_COLS["orders"])
    chain_bad = (A < P) | (Cc < A) | (D < Cc) | (D < P) | (E < P)
    C["orders"]["dq_chronologie_incoherente"] = chain_bad.fillna(False).astype(int).values
    C["orders"]["dq_livree_sans_date"] = ((od["order_status"] == "delivered") & D.isna()).astype(int).values
    return C


# ================================================================== Q13
def build_rules(T):
    """Retourne [(table, dimension, règle, Series booléenne 'conforme')]."""
    R = []
    for t, cols in REQUIRED.items():
        for c in cols:
            R.append((t, "Complétude", f"{c} renseigné", T[t][c].notna()))
    from olist_meta import GRAIN as G
    keys = {"customers": ["customer_id"], "geolocation": ["geolocation_zip_code_prefix"], "order_items": ["order_id", "order_item_id"],
            "payments": ["order_id", "payment_sequential"], "reviews": ["review_id"], "orders": ["order_id"],
            "products": ["product_id"], "sellers": ["seller_id"], "translation": ["product_category_name"]}
    for t, k in keys.items():
        R.append((t, "Unicité", "clé " + "+".join(k) + " unique", ~T[t].duplicated(k, keep="first")))
    R.append(("customers", "Unicité", "ligne complète unique", ~T["customers"].duplicated(keep="first")))

    z5 = lambda s: s.astype("string").str.fullmatch(r"\d{5}").fillna(False)
    R += [
        ("customers", "Validité", "code postal sur 5 chiffres", z5(T["customers"]["customer_zip_code_prefix"])),
        ("customers", "Validité", "État dans les 27 UF", T["customers"]["customer_state"].isin(STATES_BR)),
        ("sellers", "Validité", "code postal sur 5 chiffres", z5(T["sellers"]["seller_zip_code_prefix"])),
        ("sellers", "Validité", "État dans les 27 UF", T["sellers"]["seller_state"].isin(STATES_BR)),
        ("geolocation", "Validité", "code postal sur 5 chiffres", z5(T["geolocation"]["geolocation_zip_code_prefix"])),
        ("geolocation", "Validité", "coordonnées dans le Brésil",
         T["geolocation"]["geolocation_lat"].between(-34, 6) & T["geolocation"]["geolocation_lng"].between(-74, -34)),
        ("order_items", "Validité", "price > 0", T["order_items"]["price"] > 0),
        ("order_items", "Validité", "freight_value >= 0", T["order_items"]["freight_value"] >= 0),
        ("payments", "Validité", "payment_value > 0", T["payments"]["payment_value"] > 0),
        ("payments", "Validité", "payment_installments >= 1", T["payments"]["payment_installments"] >= 1),
        ("payments", "Validité", "payment_type dans la liste", T["payments"]["payment_type"].isin(PAYMENT_TYPES)),
        ("reviews", "Validité", "review_score entre 1 et 5", T["reviews"]["review_score"].between(1, 5)),
        ("orders", "Validité", "order_status dans la liste", T["orders"]["order_status"].isin(ORDER_STATUS)),
        ("products", "Validité", "poids > 0", T["products"]["product_weight_g"] > 0),
    ]
    o = T["orders"]
    P, A, C, D, E = (o[c] for c in DATE_COLS["orders"])
    dl = o["order_status"] == "delivered"
    R += [
        ("orders", "Cohérence", "approbation >= achat", ~(A < P)),
        ("orders", "Cohérence", "remise transporteur >= approbation", ~(C < A)),
        ("orders", "Cohérence", "livraison client >= remise transporteur", ~(D < C)),
        ("orders", "Cohérence", "estimée >= achat", ~(E < P)),
        ("orders", "Cohérence", "delivered => date de livraison renseignée", ~(dl & D.isna())),
        ("orders", "Cohérence", "customer_id existe dans customers", o["customer_id"].isin(set(T["customers"]["customer_id"]))),
        ("order_items", "Cohérence", "order_id existe dans orders", T["order_items"]["order_id"].isin(set(o["order_id"]))),
        ("order_items", "Cohérence", "product_id existe dans products", T["order_items"]["product_id"].isin(set(T["products"]["product_id"]))),
        ("order_items", "Cohérence", "seller_id existe dans sellers", T["order_items"]["seller_id"].isin(set(T["sellers"]["seller_id"]))),
        ("payments", "Cohérence", "order_id existe dans orders", T["payments"]["order_id"].isin(set(o["order_id"]))),
        ("reviews", "Cohérence", "order_id existe dans orders", T["reviews"]["order_id"].isin(set(o["order_id"]))),
        ("reviews", "Cohérence", "réponse >= création", ~(T["reviews"]["review_answer_timestamp"] < T["reviews"]["review_creation_date"])),
        ("products", "Cohérence", "catégorie présente dans la traduction", T["products"]["product_category_name"].isin(set(T["translation"]["product_category_name"]))),
        ("customers", "Cohérence", "préfixe postal présent dans geolocation", T["customers"]["customer_zip_code_prefix"].isin(set(T["geolocation"]["geolocation_zip_code_prefix"]))),
        ("sellers", "Cohérence", "préfixe postal présent dans geolocation", T["sellers"]["seller_zip_code_prefix"].isin(set(T["geolocation"]["geolocation_zip_code_prefix"]))),
    ]
    it, pay = T["order_items"], T["payments"]
    a = (it["price"] + it["freight_value"]).groupby(it["order_id"]).sum()
    p = pay.groupby("order_id")["payment_value"].sum()
    both = pd.concat([a.rename("a"), p.rename("p")], axis=1).dropna()
    R.append(("orders", "Cohérence", "paiements = articles + transport (±0,01) [commandes avec les deux]", (both["p"] - both["a"]).abs() <= 0.01))
    return R


def q13_quality(T_raw, T_clean):
    section("Q13 - Rapport qualité avant / après")
    before, after = build_rules(T_raw), build_rules(T_clean)
    rows = []
    for (t, d, n, sb), (_, _, _, sa) in zip(before, after):
        rows.append({"table": t, "dimension": d, "règle": n, "avant_%": round(100 * sb.mean(), 2) if len(sb) else np.nan,
                     "après_%": round(100 * sa.mean(), 2) if len(sa) else np.nan,
                     "lignes_avant": len(sb), "lignes_après": len(sa)})
    det = pd.DataFrame(rows)
    det["gain_pts"] = (det["après_%"] - det["avant_%"]).round(2)
    RES["Q13_detail_regles"] = det
    by_td = det.groupby(["table", "dimension"])[["avant_%", "après_%"]].mean().round(2).reset_index()
    RES["Q13_par_table"] = by_td.pivot(index="table", columns="dimension", values=["avant_%", "après_%"]).round(2).reset_index()
    RES["Q13_par_table"].columns = [" ".join(c).strip() if isinstance(c, tuple) else c for c in RES["Q13_par_table"].columns]
    glob = det.groupby("dimension")[["avant_%", "après_%"]].mean().round(2)
    glob["gain_pts"] = (glob["après_%"] - glob["avant_%"]).round(2)
    glob.loc["Score global"] = glob.mean().round(2)
    RES["Q13_synthese"] = glob.reset_index()
    print(RES["Q13_synthese"].to_string(index=False))
    return det


# ================================================================== figures
def figures(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fd = Path(out) / "figures"
    fd.mkdir(exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    BLUE, ORANGE = "#2F5D8A", "#E08A2E"

    m = RES["Q8_valeurs_manquantes"]
    m = m[m.manquants > 0].sort_values("manquants_%").tail(15)
    if len(m):
        fig, ax = plt.subplots(figsize=(8, 0.38 * len(m) + 1.2))
        ax.barh(m["table"] + "." + m["colonne"], m["manquants_%"], color=BLUE)
        for y, v in enumerate(m["manquants_%"]):
            ax.text(v + 0.5, y, f"{v:.1f} %", va="center", fontsize=8)
        ax.set_xlabel("Valeurs manquantes (%)")
        ax.set_title("Colonnes les plus incomplètes (données brutes)")
        fig.tight_layout()
        fig.savefig(fd / "fig1_valeurs_manquantes.png", dpi=200)
        plt.close(fig)

    s = RES["Q13_synthese"]
    fig, ax = plt.subplots(figsize=(8, 4))
    x = np.arange(len(s))
    ax.bar(x - 0.2, s["avant_%"], 0.4, label="Avant", color=ORANGE)
    ax.bar(x + 0.2, s["après_%"], 0.4, label="Après", color=BLUE)
    for i, (a, b) in enumerate(zip(s["avant_%"], s["après_%"])):
        ax.text(i - 0.2, a + 0.5, f"{a:.1f}", ha="center", fontsize=8)
        ax.text(i + 0.2, b + 0.5, f"{b:.1f}", ha="center", fontsize=8)
    ax.set_xticks(x)
    ax.set_xticklabels(s["dimension"])
    ax.set_ylim(0, 110)
    ax.set_ylabel("Conformité (%)")
    ax.set_title("Qualité des données avant et après transformation")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(fd / "fig2_qualite_avant_apres.png", dpi=200)
    plt.close(fig)

    j = RES["Q11_lignes_apres_jointures"]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.bar(j["étape"], j["lignes"], color=[BLUE] + [ORANGE] * (len(j) - 1))
    for i, v in enumerate(j["lignes"]):
        ax.text(i, v, f"{v:,}".replace(",", " "), ha="center", va="bottom", fontsize=8)
    ax.set_ylabel("Nombre de lignes")
    ax.set_title("Lignes après jointures successives depuis orders")
    fig.tight_layout()
    fig.savefig(fd / "fig3_multiplication_jointures.png", dpi=200)
    plt.close(fig)


# ================================================================== main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="dossier contenant les 9 CSV")
    ap.add_argument("--out", default="resultats", help="dossier de sortie")
    ap.add_argument("--db", default="sqlite:///olist_audit.db", help="URL SQLAlchemy (PostgreSQL ou SQLite)")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    db = Db(a.db)

    raw = q6_staging(a.data, db)
    T = typed(raw)
    q7_dictionary(raw, T)
    q8_integrity(raw)
    q9_customer_keys(raw)
    q10_date_formats(raw)
    q10_consistency(T)
    q11_join_explosion(T)

    rejets = []
    C = q12_clean(raw, rejets)
    Tc = typed(C)
    for t, df in Tc.items():
        db.write(df, t, "clean")
    q13_quality(T, Tc)

    # rejets
    rej_sum = []
    for r in rejets:
        t, mot = r["table"].iloc[0], r["motif"].iloc[0]
        r.to_csv(out / f"rejets_{t}_{re.sub(r'[^a-z]+', '_', mot.lower())[:25]}.csv", index=False)
        rej_sum.append({"table": t, "motif": mot, "lignes_rejetées": len(r)})
    RES["Q12_rejets"] = pd.DataFrame(rej_sum or [{"table": "-", "motif": "aucun rejet", "lignes_rejetées": 0}])

    # volumes avant / après
    RES["Q12_volumes_avant_apres"] = pd.DataFrame([{"table": t, "lignes_avant": len(raw[t]), "lignes_après": len(C[t]),
                                                     "différence": len(C[t]) - len(raw[t])} for t in FILES])

    with pd.ExcelWriter(out / "audit_resultats.xlsx") as xw:
        for name, df in RES.items():
            d = df.copy()
            for c in d.columns:
                if pd.api.types.is_datetime64_any_dtype(d[c]):
                    d[c] = d[c].astype(str)
            d.to_excel(xw, sheet_name=name[:31], index=False)
    RES["Q7_dictionnaire"].to_csv(out / "dictionnaire_donnees.csv", index=False, encoding="utf-8-sig")
    RES["Q13_detail_regles"].to_csv(out / "rapport_qualite_detail.csv", index=False, encoding="utf-8-sig")
    RES["Q13_synthese"].to_csv(out / "rapport_qualite_synthese.csv", index=False, encoding="utf-8-sig")
    for t, df in Tc.items():
        df.to_csv(out / f"clean_{t}.csv", index=False)
    figures(out)
    print(f"\nTerminé. Résultats dans : {out.resolve()}")


if __name__ == "__main__":
    main()
