#!/usr/bin/env python3
"""Partie 9 (Q71 à Q76) : Logistics Intelligence et expérience client, calculée sur le Data Warehouse (schéma dw).

    python etl/analyse_partie9.py --db postgresql://postgres:MOT_DE_PASSE@localhost:5432/olist_dw

  Q71  décomposition du cycle : approbation, préparation, transport
  Q72  délais réels et estimés par État du client et par catégorie de produits
  Q73  distance vendeur-client (haversine) et lien avec délai et frais de transport
  Q74  poids, frais de transport et satisfaction
  Q75  évaluations des commandes livrées à temps et en retard
  Q76  SLA simulés : taux de violation par étape, par État et par vendeur

Choix méthodologiques (à citer dans le rapport) :
  - Périmètre : commandes au statut delivered avec une date de livraison client.
  - Délais d'étape : mêmes règles que dw_ajout_delais_q50.sql (NULL si la chronologie de l'étape est incohérente).
  - Retard = date de livraison - date estimée, en jours calendaires (comme l'indicateur 52) ; à temps si écart <= 0.
  - Distance : formule de haversine entre le préfixe postal du vendeur et celui du client (coordonnées médianes
    de dim_geographie). Analyse limitée aux commandes à UN SEUL vendeur (les commandes multi-vendeurs n'ont
    pas de distance unique) ; préfixes inconnus (clé -1) exclus.
  - Évaluation retenue : la dernière de chaque commande (is_latest_review_of_order = 1).
  - Catégories : une commande à plusieurs catégories compte dans chacune (comme en Partie 7).
  - SLA simulés : paramètres modifiables en ligne de commande (--sla-approbation, --sla-preparation, --sla-transport).

Sorties : resultats/partie9/*.csv (séparateur « ; », décimale « , ») et resultats/partie9/figures/*.png.
Lecture seule sur la base.
"""
import argparse
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

ETL_DIR = Path(__file__).resolve().parent
BLUE, ORANGE, GREY, RED = "#2F5D8A", "#E08A2E", "#8A8A8A", "#B03A2E"
RESUME = []
MIN_CAT, MIN_ETAT, MIN_VENDEUR = 100, 100, 30      # effectifs minimum pour afficher un groupe


# ---------------------------------------------------------------- outils

def requete(conn, sql, **params):
    return pd.read_sql(text(sql), conn, params=params)


def ecrire(df, dossier, nom):
    df.to_csv(dossier / nom, sep=";", decimal=",", index=False, encoding="utf-8-sig")


def noter(mesure, valeur):
    RESUME.append({"mesure": mesure, "valeur": valeur})
    print(f"  {mesure} : {valeur}")


def p90(s):
    return s.quantile(0.9)


def haversine_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lng2 - lng1) / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


def figure(dossier, nom, fig):
    fig.tight_layout()
    fig.savefig(dossier / "figures" / nom, dpi=200)
    plt.close(fig)


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)


# ---------------------------------------------------------------- données

def charger(conn):
    base = requete(conn, """
        SELECT o.order_id, g.etat, f.achat_ts, f.livraison_ts, f.estimee_ts,
               extract(epoch FROM f.livraison_ts - f.achat_ts) / 86400 AS delai_total,
               extract(epoch FROM f.estimee_ts - f.achat_ts) / 86400 AS delai_estime,
               (f.livraison_ts::date - f.estimee_ts::date) AS ecart_j,
               CASE WHEN o.order_approved_at >= o.order_purchase_timestamp
                    THEN extract(epoch FROM o.order_approved_at - o.order_purchase_timestamp) / 86400 END AS d_approbation,
               CASE WHEN o.order_delivered_carrier_date >= o.order_approved_at
                    THEN extract(epoch FROM o.order_delivered_carrier_date - o.order_approved_at) / 86400 END AS d_preparation,
               CASE WHEN o.order_delivered_customer_date >= o.order_delivered_carrier_date
                    THEN extract(epoch FROM o.order_delivered_customer_date - o.order_delivered_carrier_date) / 86400 END AS d_transport
        FROM dw.fact_commandes f
        JOIN clean_final.orders o USING (order_id)
        JOIN dw.dim_geographie g ON g.geographie_key = f.geographie_client_key
        WHERE o.order_status = 'delivered' AND f.livraison_ts IS NOT NULL""")
    base["a_temps"] = (base["ecart_j"] <= 0).astype(int)
    base["retard_j"] = base["ecart_j"].clip(lower=0)

    ordres = requete(conn, """
        SELECT v.order_id, count(DISTINCT v.vendeur_key) AS nb_vendeurs, min(v.vendeur_key) AS vendeur_key,
               min(v.geographie_vendeur_key) AS geo_vendeur, min(v.geographie_client_key) AS geo_client,
               sum(v.price) AS prix, sum(v.freight_value) AS transport, count(*) AS articles,
               sum(p.poids_g) AS poids_g, bool_or(p.poids_g IS NULL OR p.poids_g = 0) AS poids_manquant
        FROM dw.fact_ventes v JOIN dw.dim_produit p ON p.produit_key = v.produit_key
        GROUP BY 1""")
    geo = requete(conn, "SELECT geographie_key, latitude, longitude FROM dw.dim_geographie WHERE geographie_key <> -1")
    gv = geo.rename(columns={"geographie_key": "geo_vendeur", "latitude": "lat_v", "longitude": "lng_v"})
    gc = geo.rename(columns={"geographie_key": "geo_client", "latitude": "lat_c", "longitude": "lng_c"})
    ordres = ordres.merge(gv, on="geo_vendeur", how="left").merge(gc, on="geo_client", how="left")
    ordres["distance_km"] = haversine_km(ordres.lat_v, ordres.lng_v, ordres.lat_c, ordres.lng_c)

    notes = requete(conn, """SELECT order_id, review_score, est_negative FROM dw.fact_evaluations
                             WHERE is_latest_review_of_order = 1""")
    cats = requete(conn, """SELECT DISTINCT v.order_id, p.categorie_en AS categorie
                            FROM dw.fact_ventes v JOIN dw.dim_produit p ON p.produit_key = v.produit_key""")
    df = base.merge(ordres, on="order_id", how="left").merge(notes, on="order_id", how="left")
    return df, cats


# ---------------------------------------------------------------- Q71

def q71(df, out):
    print("\nQ71 - Décomposition du cycle de commande")
    etapes = {"approbation": "d_approbation", "préparation (vendeur)": "d_preparation", "transport": "d_transport"}
    lignes = []
    for nom, col in etapes.items():
        s = df[col].dropna()
        lignes.append({"étape": nom, "commandes": len(s), "moyenne_j": s.mean(), "mediane_j": s.median(), "p90_j": p90(s)})
    t = pd.DataFrame(lignes)
    t["part_du_cycle"] = t["moyenne_j"] / t["moyenne_j"].sum()
    ecrire(t, out, "q71_cycle_etapes.csv")
    for r in t.itertuples():
        noter(f"Étape {r[1]} : moyenne, médiane, P90 (jours) ; part du cycle",
              f"{r.moyenne_j:.2f} ; {r.mediane_j:.2f} ; {r.p90_j:.2f} ; {r.part_du_cycle * 100:.1f} %")
    noter("Étape la plus longue en moyenne", t.sort_values("moyenne_j").iloc[-1]["étape"])

    d = df[df.etat != "XX"].groupby("etat").agg(commandes=("order_id", "size"), approbation=("d_approbation", "mean"),
                                                 preparation=("d_preparation", "mean"), transport=("d_transport", "mean"),
                                                 delai_total=("delai_total", "mean"))
    d = d[d.commandes >= MIN_ETAT].sort_values("delai_total", ascending=False).reset_index()
    ecrire(d, out, "q71_cycle_par_etat.csv")

    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.bar(t["étape"], t["moyenne_j"], color=[BLUE, ORANGE, GREY], label="moyenne")
    ax.errorbar(t["étape"], t["mediane_j"], fmt="D", color="black", label="médiane")
    ax.set_ylabel("Jours")
    ax.set_title("Durée moyenne des étapes du cycle (commandes livrées)")
    ax.legend(frameon=False)
    style(ax)
    figure(out, "fig_q71_cycle.png", fig)

    fig, ax = plt.subplots(figsize=(9, 4.2))
    x = np.arange(len(d))
    bas = np.zeros(len(d))
    for col, c in (("approbation", BLUE), ("preparation", ORANGE), ("transport", GREY)):
        ax.bar(x, d[col], bottom=bas, color=c, label=col)
        bas += d[col].fillna(0).values
    ax.set_xticks(x)
    ax.set_xticklabels(d["etat"])
    ax.set_ylabel("Jours (moyenne)")
    ax.set_title("Cycle par État du client, du plus long au plus court")
    ax.legend(frameon=False)
    style(ax)
    figure(out, "fig_q71_cycle_par_etat.png", fig)


# ---------------------------------------------------------------- Q72

def q72(df, cats, out):
    print("\nQ72 - Délais réels et estimés par État et par catégorie")

    def agreger(g, cle):
        r = g.groupby(cle).agg(commandes=("order_id", "size"), delai_reel_j=("delai_total", "mean"),
                               delai_estime_j=("delai_estime", "mean"), taux_a_temps=("a_temps", "mean"),
                               retard_moyen_j=("retard_j", lambda s: s[s > 0].mean())).reset_index()
        r["marge_j"] = r["delai_estime_j"] - r["delai_reel_j"]      # > 0 : l'estimation est prudente
        return r

    e = agreger(df[df.etat != "XX"], "etat")
    e = e[e.commandes >= MIN_ETAT].sort_values("taux_a_temps")
    ecrire(e, out, "q72_reel_vs_estime_par_etat.csv")
    pire = e.iloc[0]
    noter("État au plus faible taux de livraison à temps", f"{pire.etat} ({pire.taux_a_temps * 100:.1f} %)")
    noter("Marge moyenne estimé - réel, tous États (jours)", round(float(df.delai_estime.mean() - df.delai_total.mean()), 2))

    c = agreger(df[["order_id", "delai_total", "delai_estime", "a_temps", "retard_j"]].merge(cats, on="order_id"), "categorie")
    c = c[c.commandes >= MIN_CAT].sort_values("taux_a_temps")
    ecrire(c, out, "q72_reel_vs_estime_par_categorie.csv")
    noter("Catégories au plus faible taux à temps (>= 100 commandes)",
          "; ".join(f"{r.categorie} {r.taux_a_temps * 100:.1f} %" for r in c.head(3).itertuples()))

    fig, ax = plt.subplots(figsize=(6.5, 5))
    ax.scatter(e["delai_estime_j"], e["delai_reel_j"], s=e["commandes"] / 40, color=BLUE, alpha=0.7)
    for r in e.itertuples():
        ax.annotate(r.etat, (r.delai_estime_j, r.delai_reel_j), fontsize=8, xytext=(3, 3), textcoords="offset points")
    lim = [0, max(e.delai_estime_j.max(), e.delai_reel_j.max()) * 1.05]
    ax.plot(lim, lim, ls="--", color=GREY)
    ax.set_xlabel("Délai estimé moyen (jours)")
    ax.set_ylabel("Délai réel moyen (jours)")
    ax.set_title("Réel contre estimé par État (taille = commandes)\nsous la diagonale : livré plus vite que promis")
    style(ax)
    figure(out, "fig_q72_reel_vs_estime_etat.png", fig)

    t = c.head(12).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(t["categorie"], t["taux_a_temps"] * 100, color=ORANGE)
    ax.set_xlabel("Livraisons à temps (%)")
    ax.set_title("12 catégories avec le plus faible taux de livraison à temps")
    style(ax)
    figure(out, "fig_q72_categories.png", fig)


# ---------------------------------------------------------------- Q73

def q73(df, out):
    print("\nQ73 - Distance vendeur-client, délai et frais de transport")
    d = df[(df.nb_vendeurs == 1) & df.distance_km.notna()].copy()
    noter("Commandes à un seul vendeur avec distance connue", f"{len(d)} sur {len(df)}")
    d["transport_pct_prix"] = d["transport"] / d["prix"]
    cor = []
    for var in ("delai_total", "d_transport", "transport", "transport_pct_prix"):
        s = d[["distance_km", var]].dropna()
        cor.append({"variable": var, "n": len(s), "pearson": s.corr().iloc[0, 1],
                    "spearman": s.corr(method="spearman").iloc[0, 1]})
    cor = pd.DataFrame(cor)
    ecrire(cor, out, "q73_correlations.csv")
    for r in cor.itertuples():
        noter(f"Corrélation distance - {r.variable} (Pearson ; Spearman)", f"{r.pearson:.2f} ; {r.spearman:.2f}")

    bornes = [0, 100, 300, 600, 1000, 1500, 2500, 10000]
    d["tranche_km"] = pd.cut(d["distance_km"], bornes, right=False, labels=[f"{a}-{b}" for a, b in zip(bornes[:-1], bornes[1:])])
    t = d.groupby("tranche_km", observed=True).agg(commandes=("order_id", "size"), delai_total_j=("delai_total", "mean"),
                                                   transport_j=("d_transport", "mean"), frais_transport=("transport", "mean"),
                                                   transport_pct_prix=("transport_pct_prix", "median"),
                                                   taux_a_temps=("a_temps", "mean")).reset_index()
    ecrire(t, out, "q73_par_tranche_distance.csv")

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].bar(t["tranche_km"].astype(str), t["delai_total_j"], color=BLUE)
    axes[0].set_ylabel("Délai de livraison moyen (jours)")
    axes[1].bar(t["tranche_km"].astype(str), t["frais_transport"], color=ORANGE)
    axes[1].set_ylabel("Frais de transport moyens (BRL)")
    for ax in axes:
        ax.set_xlabel("Distance vendeur-client (km)")
        ax.tick_params(axis="x", rotation=45)
        style(ax)
    fig.suptitle("Distance, délai et frais de transport")
    figure(out, "fig_q73_distance.png", fig)


# ---------------------------------------------------------------- Q74

def q74(df, out):
    print("\nQ74 - Poids, frais de transport et satisfaction")
    d = df[(~df.poids_manquant.fillna(True).astype(bool)) & (df.poids_g > 0) & df.review_score.notna()].copy()
    d["transport_pct_prix"] = d["transport"] / d["prix"]
    noter("Commandes avec poids connu et évaluation", f"{len(d)} sur {len(df)}")
    cor = []
    for a, b in (("poids_g", "transport"), ("poids_g", "review_score"), ("transport", "review_score"),
                 ("transport_pct_prix", "review_score")):
        s = d[[a, b]].dropna()
        cor.append({"variables": f"{a} / {b}", "n": len(s), "pearson": s.corr().iloc[0, 1],
                    "spearman": s.corr(method="spearman").iloc[0, 1]})
    cor = pd.DataFrame(cor)
    ecrire(cor, out, "q74_correlations.csv")
    for r in cor.itertuples():
        noter(f"Corrélation {r.variables} (Pearson ; Spearman)", f"{r.pearson:.2f} ; {r.spearman:.2f}")

    d["tranche_poids"] = pd.cut(d["poids_g"], [0, 250, 500, 1000, 2000, 5000, 1e9], right=False,
                                labels=["<250 g", "250-500 g", "0,5-1 kg", "1-2 kg", "2-5 kg", ">5 kg"])
    t = d.groupby("tranche_poids", observed=True).agg(commandes=("order_id", "size"), frais_transport=("transport", "mean"),
                                                      transport_pct_prix=("transport_pct_prix", "median"),
                                                      score_moyen=("review_score", "mean"),
                                                      taux_negatif=("est_negative", "mean"),
                                                      taux_a_temps=("a_temps", "mean")).reset_index()
    ecrire(t, out, "q74_par_tranche_poids.csv")

    d["tranche_transport"] = pd.qcut(d["transport_pct_prix"], 5, duplicates="drop")
    q = d.groupby("tranche_transport", observed=True).agg(commandes=("order_id", "size"), score_moyen=("review_score", "mean"),
                                                          taux_negatif=("est_negative", "mean")).reset_index()
    q["tranche_transport"] = q["tranche_transport"].astype(str)
    ecrire(q, out, "q74_par_quintile_transport_pct_prix.csv")

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].bar(t["tranche_poids"].astype(str), t["frais_transport"], color=ORANGE)
    axes[0].set_ylabel("Frais de transport moyens (BRL)")
    axes[0].set_xlabel("Poids de la commande")
    axes[1].bar(q["tranche_transport"], q["score_moyen"], color=BLUE)
    axes[1].set_ylim(3, 5)
    axes[1].set_ylabel("Score moyen")
    axes[1].set_xlabel("Quintile de frais de transport / prix")
    axes[1].tick_params(axis="x", rotation=30, labelsize=7)
    for ax in axes:
        style(ax)
    figure(out, "fig_q74_poids_transport_satisfaction.png", fig)


# ---------------------------------------------------------------- Q75

def q75(df, out):
    print("\nQ75 - Évaluations : à temps contre en retard")
    d = df[df.review_score.notna()].copy()
    g = d.groupby("a_temps").agg(commandes=("order_id", "size"), score_moyen=("review_score", "mean"),
                                 taux_negatif=("est_negative", "mean")).reset_index()
    g["situation"] = g["a_temps"].map({1: "à temps", 0: "en retard"})
    ecrire(g, out, "q75_a_temps_vs_retard.csv")
    for r in g.itertuples():
        noter(f"{r.situation} : commandes, score moyen, évaluations négatives",
              f"{r.commandes} ; {r.score_moyen:.2f} ; {r.taux_negatif * 100:.1f} %")

    d["classe_retard"] = pd.cut(d["ecart_j"], [-1000, 0, 3, 7, 14, 1000], labels=["à temps", "1-3 j", "4-7 j", "8-14 j", ">14 j"])
    c = d.groupby("classe_retard", observed=True).agg(commandes=("order_id", "size"), score_moyen=("review_score", "mean"),
                                                      taux_negatif=("est_negative", "mean")).reset_index()
    ecrire(c, out, "q75_par_classe_retard.csv")
    noter("Score moyen par classe de retard", "; ".join(f"{r.classe_retard} {r.score_moyen:.2f}" for r in c.itertuples()))

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(c["classe_retard"].astype(str), c["score_moyen"], color=[BLUE] + [ORANGE] * (len(c) - 1))
    for i, (s, n) in enumerate(zip(c["score_moyen"], c["taux_negatif"])):
        ax.text(i, s + 0.05, f"{s:.2f}\n({n * 100:.0f} % neg.)", ha="center", fontsize=8)
    ax.set_ylim(0, 5.5)
    ax.set_ylabel("Score moyen")
    ax.set_xlabel("Retard par rapport à la date estimée")
    ax.set_title("Satisfaction selon le retard de livraison")
    style(ax)
    figure(out, "fig_q75_satisfaction_retard.png", fig)


# ---------------------------------------------------------------- Q76

def q76(df, out, sla):
    print(f"\nQ76 - SLA simulés (approbation <= {sla[0]} j, préparation <= {sla[1]} j, transport <= {sla[2]} j)")
    d = df.copy()
    d["v_approbation"] = (d["d_approbation"] > sla[0]).where(d["d_approbation"].notna())
    d["v_preparation"] = (d["d_preparation"] > sla[1]).where(d["d_preparation"].notna())
    d["v_transport"] = (d["d_transport"] > sla[2]).where(d["d_transport"].notna())
    d["v_promesse"] = (d["a_temps"] == 0)
    d["v_une_etape"] = d[["v_approbation", "v_preparation", "v_transport"]].fillna(False).any(axis=1)
    cols = ["v_approbation", "v_preparation", "v_transport", "v_promesse", "v_une_etape"]
    syn = pd.DataFrame({"SLA": ["approbation", "préparation", "transport", "promesse client (date estimée)", "au moins une étape"],
                        "seuil_j": [sla[0], sla[1], sla[2], "date estimée", "-"],
                        "taux_violation": [d[c].astype(float).mean() for c in cols]})
    ecrire(syn, out, "q76_sla_synthese.csv")
    for r in syn.itertuples():
        noter(f"Violation SLA {r.SLA}", f"{r.taux_violation * 100:.1f} %")

    e = d[d.etat != "XX"].groupby("etat").agg(commandes=("order_id", "size"), **{c: (c, lambda s: s.astype(float).mean()) for c in cols})
    e = e[e.commandes >= MIN_ETAT].sort_values("v_une_etape", ascending=False).reset_index()
    ecrire(e, out, "q76_violations_par_etat.csv")

    v = d[(d.nb_vendeurs == 1)].groupby("vendeur_key").agg(commandes=("order_id", "size"),
                                                           v_preparation=("v_preparation", lambda s: s.astype(float).mean()),
                                                           score_moyen=("review_score", "mean"))
    v = v[v.commandes >= MIN_VENDEUR].sort_values("v_preparation", ascending=False).reset_index()
    ecrire(v.head(50), out, "q76_vendeurs_violations_preparation_top50.csv")
    noter("Vendeurs (>= 30 commandes) analysés ; part avec plus de 30 % de violations de préparation",
          f"{len(v)} ; {(v.v_preparation > 0.30).mean() * 100:.1f} %")

    # lien SLA / satisfaction : la violation de la promesse coûte-t-elle en score ?
    s = d[d.review_score.notna()].groupby("v_une_etape")["review_score"].mean()
    noter("Score moyen sans / avec violation d'une étape", f"{s.get(False, np.nan):.2f} / {s.get(True, np.nan):.2f}")

    t = e.head(12).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(t["etat"], t["v_une_etape"] * 100, color=RED)
    ax.set_xlabel("Commandes avec au moins une violation de SLA (%)")
    ax.set_title("États les plus exposés aux violations (SLA simulés)")
    style(ax)
    figure(out, "fig_q76_violations_etat.png", fig)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("OLIST_DB"), help="URL PostgreSQL (ou variable OLIST_DB)")
    ap.add_argument("--out", default=str(ETL_DIR.parent / "resultats" / "partie9"), help="dossier des résultats")
    ap.add_argument("--sla-approbation", type=float, default=1.0, help="SLA d'approbation, en jours")
    ap.add_argument("--sla-preparation", type=float, default=3.0, help="SLA de préparation par le vendeur, en jours")
    ap.add_argument("--sla-transport", type=float, default=10.0, help="SLA de transport, en jours")
    a = ap.parse_args()
    if not a.db:
        sys.exit("Indiquez --db ou la variable d'environnement OLIST_DB")

    out = Path(a.out)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    url = a.db.replace("+psycopg2", "")
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg2://", 1))
    with engine.connect() as conn:
        if requete(conn, "SELECT to_regclass('dw.fact_commandes') IS NOT NULL AS ok").iloc[0, 0] is False:
            sys.exit("Le schéma dw est vide : lancez d'abord python etl/charger_dw.py")
        df, cats = charger(conn)
    noter("Commandes livrées analysées", len(df))
    q71(df, out)
    q72(df, cats, out)
    q73(df, out)
    q74(df, out)
    q75(df, out)
    q76(df, out, (a.sla_approbation, a.sla_preparation, a.sla_transport))

    ecrire(pd.DataFrame(RESUME), out, "resume_partie9.csv")
    print(f"\nTerminé -> {out}")


if __name__ == "__main__":
    main()
