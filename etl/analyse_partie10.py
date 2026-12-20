#!/usr/bin/env python3
"""Partie 10 (Q77 à Q82) : Seller Intelligence et Payment Intelligence, calculée sur le Data Warehouse (schéma dw).

    python etl/analyse_partie10.py --db postgresql://postgres:MOT_DE_PASSE@localhost:5432/olist_dw

  Q77  concentration du GMV (Lorenz, Gini, HHI, top 10) et vendeurs stratégiques (classe A de Pareto)
  Q78  score multicritère normalisé des vendeurs (ventes, logistique, satisfaction)
  Q79  justification des pondérations et analyse de sensibilité du classement
  Q80  moyens de paiement et mensualités par État du client et par tranche de montant
  Q81  rapprochement financier au grain commande et investigation des écarts
  Q82  recommandations : à rédiger dans le rapport à partir de resume_partie10.csv

Choix méthodologiques (à citer dans le rapport) :
  - GMV = somme de price (hors transport) des commandes dont le statut n'est ni canceled ni unavailable,
    comme en Parties 5 et 6.
  - Logistique et satisfaction : commandes delivered à UN SEUL vendeur (même règle qu'en Partie 9, car une
    commande multi-vendeurs n'a pas de délai ni de note attribuable à un vendeur). Évaluation = la dernière
    de la commande. Retard = date de livraison - date estimée, en jours calendaires ; à temps si écart <= 0.
  - Score vendeur : seuls les vendeurs avec au moins --min-commandes commandes livrées à un seul vendeur sont
    classés (défaut 30). Les autres restent comptés dans la concentration du GMV (Q77).
  - Normalisation par défaut : rang percentile (robuste aux valeurs extrêmes du GMV). Les variantes min-max
    winsorisé et z-score du log servent à tester la sensibilité (Q79).
  - Pondérations par défaut : ventes 40 %, logistique 30 %, satisfaction 30 %. La logistique est la moyenne du
    taux de livraison à temps et du délai de préparation inversé.
  - Rapprochement : articles (price + freight_value) et paiements sont agrégés AU GRAIN COMMANDE avant toute
    jointure, pour éviter la double comptabilisation documentée en Partie 2 (jusqu'à +28,55 % sur les paiements).
    Tolérance d'égalité : 0,01 BRL.

Les paiements sont lus dans --table-paiements (défaut clean_final.payments, colonnes d'origine order_id,
payment_sequential, payment_type, payment_installments, payment_value). Adaptez si votre DW a une autre table.

Sorties : resultats/partie10/*.csv (séparateur « ; », décimale « , ») et resultats/partie10/figures/*.png.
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
MIN_ETAT = 100
TOL = 0.01
STATUTS_EXCLUS = "('canceled','unavailable')"


# ---------------------------------------------------------------- outils

def requete(conn, sql, **params):
    return pd.read_sql(text(sql), conn, params=params)


def ecrire(df, dossier, nom):
    df.to_csv(dossier / nom, sep=";", decimal=",", index=False, encoding="utf-8-sig")


def noter(mesure, valeur):
    RESUME.append({"mesure": mesure, "valeur": valeur})
    print(f"  {mesure} : {valeur}")


def figure(dossier, nom, fig):
    fig.tight_layout()
    fig.savefig(dossier / "figures" / nom, dpi=200)
    plt.close(fig)


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)


def gini(x):
    x = np.sort(np.asarray(x, dtype=float))
    n = len(x)
    if n == 0 or x.sum() == 0:
        return np.nan
    c = np.cumsum(x)
    return (n + 1 - 2 * (c / c[-1]).sum()) / n


# ---------------------------------------------------------------- données

def charger(conn, table_paiements):
    ventes = requete(conn, f"""
        SELECT v.order_id, v.vendeur_key, v.price, v.freight_value, g.etat AS etat_vendeur
        FROM dw.fact_ventes v
        JOIN clean_final.orders o USING (order_id)
        LEFT JOIN dw.dim_geographie g ON g.geographie_key = v.geographie_vendeur_key
        WHERE o.order_status NOT IN {STATUTS_EXCLUS}""")

    livrees = requete(conn, """
        SELECT o.order_id,
               (f.livraison_ts::date - f.estimee_ts::date) AS ecart_j,
               CASE WHEN o.order_delivered_carrier_date >= o.order_approved_at
                    THEN extract(epoch FROM o.order_delivered_carrier_date - o.order_approved_at) / 86400 END AS d_preparation,
               e.review_score
        FROM dw.fact_commandes f
        JOIN clean_final.orders o USING (order_id)
        LEFT JOIN dw.fact_evaluations e ON e.order_id = o.order_id AND e.is_latest_review_of_order = 1
        WHERE o.order_status = 'delivered' AND f.livraison_ts IS NOT NULL""")
    livrees["a_temps"] = (livrees["ecart_j"] <= 0).astype(int)

    paiements = requete(conn, f"""
        SELECT p.order_id, p.payment_sequential, p.payment_type, p.payment_installments, p.payment_value
        FROM {table_paiements} p
        JOIN clean_final.orders o USING (order_id)
        WHERE o.order_status NOT IN {STATUTS_EXCLUS}""")

    commandes = requete(conn, """
        SELECT o.order_id, o.order_status, g.etat AS etat_client
        FROM clean_final.orders o
        JOIN dw.fact_commandes f USING (order_id)
        JOIN dw.dim_geographie g ON g.geographie_key = f.geographie_client_key""")

    try:   # identifiant lisible du vendeur, facultatif
        ids = requete(conn, "SELECT vendeur_key, seller_id FROM dw.dim_vendeur")
    except Exception:
        conn.rollback()
        ids = None
    return ventes, livrees, paiements, commandes, ids


# ---------------------------------------------------------------- Q77

def q77(ventes, ids, out):
    print("\nQ77 - Concentration du GMV et vendeurs stratégiques")
    s = (ventes.groupby("vendeur_key")
         .agg(gmv=("price", "sum"), commandes=("order_id", "nunique"), articles=("order_id", "size"),
              etat=("etat_vendeur", "first"))
         .sort_values("gmv", ascending=False).reset_index())
    total = s.gmv.sum()
    s["part_gmv"] = s.gmv / total
    s["part_cumulee"] = s.part_gmv.cumsum()
    s["rang"] = np.arange(1, len(s) + 1)
    s["classe_pareto"] = np.where(s.part_cumulee.shift(fill_value=0) < 0.80, "A",
                                  np.where(s.part_cumulee.shift(fill_value=0) < 0.95, "B", "C"))
    if ids is not None:
        s = s.merge(ids, on="vendeur_key", how="left")
    ecrire(s, out, "q77_vendeurs_gmv.csv")

    n = len(s)
    g = gini(s.gmv)
    hhi = float((s.part_gmv ** 2).sum() * 10000)
    top10 = s.part_gmv.head(10).sum()
    n80 = int((s.part_cumulee.shift(fill_value=0) < 0.80).sum())
    noter("Vendeurs actifs (GMV > 0)", n)
    noter("GMV total (BRL)", f"{total:,.2f}")
    noter("Part du top 10 (indicateur 57)", f"{top10 * 100:.1f} %")
    noter("Part du top 1 %", f"{s.part_gmv.head(max(1, round(n * 0.01))).sum() * 100:.1f} %")
    noter("Indice de Gini du GMV", f"{g:.3f}")
    noter("HHI (0 à 10 000)", f"{hhi:.0f}")
    noter("Vendeurs réalisant 80 % du GMV (classe A)", f"{n80} ({n80 / n * 100:.1f} % des vendeurs)")

    e = (s.groupby("etat").agg(vendeurs=("vendeur_key", "size"), gmv=("gmv", "sum")).reset_index()
         .sort_values("gmv", ascending=False))
    e["part_gmv"] = e.gmv / e.gmv.sum()
    ecrire(e, out, "q77_gmv_par_etat_vendeur.csv")
    noter("Part du GMV des vendeurs de l'État le plus important",
          f"{e.iloc[0].etat} ({e.iloc[0].part_gmv * 100:.1f} %)")

    x = np.arange(0, n + 1) / n
    lorenz = np.concatenate([[0], np.cumsum(np.sort(s.gmv.values)) / total])
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].plot(x, lorenz, color=BLUE, lw=2)
    axes[0].plot([0, 1], [0, 1], ls="--", color=GREY)
    axes[0].set_xlabel("Part cumulée des vendeurs (du plus petit au plus grand)")
    axes[0].set_ylabel("Part cumulée du GMV")
    axes[0].set_title(f"Courbe de Lorenz (Gini = {g:.2f})")
    axes[1].bar(s.rang.head(100), s.part_gmv.head(100) * 100, color=BLUE)
    ax2 = axes[1].twinx()
    ax2.plot(s.rang.head(100), s.part_cumulee.head(100) * 100, color=ORANGE, lw=2)
    ax2.axhline(80, ls="--", color=GREY)
    ax2.set_ylabel("Part cumulée (%)")
    axes[1].set_xlabel("Rang du vendeur (100 premiers)")
    axes[1].set_ylabel("Part du GMV (%)")
    axes[1].set_title("Pareto des vendeurs")
    for ax in (axes[0], axes[1]):
        style(ax)
    figure(out, "fig_q77_concentration.png", fig)
    return s


# ---------------------------------------------------------------- Q78

def normaliser(s, methode):
    s = s.astype(float)
    if methode == "rank":
        return s.rank(pct=True, method="average")
    if methode == "minmax":      # winsorisé 5 % - 95 %
        lo, hi = s.quantile(0.05), s.quantile(0.95)
        return ((s.clip(lo, hi) - lo) / (hi - lo)) if hi > lo else s * 0
    if methode == "zscore_log":
        v = np.log1p(s.clip(lower=0)) if s.min() >= 0 else s
        z = (v - v.mean()) / v.std(ddof=0)
        return z.clip(-3, 3).add(3).div(6)
    raise ValueError(methode)


def composantes(ventes, livrees, min_cmd):
    g = ventes.groupby("vendeur_key").agg(gmv=("price", "sum"), commandes=("order_id", "nunique"))
    nb = ventes.groupby("order_id").vendeur_key.nunique()
    mono = ventes[ventes.order_id.isin(nb[nb == 1].index)].drop_duplicates("order_id")[["order_id", "vendeur_key"]]
    d = mono.merge(livrees, on="order_id")
    l = d.groupby("vendeur_key").agg(commandes_livrees=("order_id", "size"), taux_a_temps=("a_temps", "mean"),
                                     prep_moy_j=("d_preparation", "mean"),
                                     score_moyen=("review_score", "mean"),
                                     taux_negatif=("review_score", lambda x: (x.dropna() <= 2).mean()),
                                     nb_notes=("review_score", "count"))
    c = g.join(l, how="left")
    c = c[(c.commandes_livrees >= min_cmd) & c.prep_moy_j.notna() & c.score_moyen.notna()].copy()
    return c.reset_index()


def calculer_score(c, poids, methode="rank"):
    wv, wl, ws = poids
    nv = normaliser(c.gmv, methode)
    nl = (normaliser(c.taux_a_temps, methode) + normaliser(-c.prep_moy_j, methode)) / 2
    ns = normaliser(c.score_moyen, methode)
    return 100 * (wv * nv + wl * nl + ws * ns), nv, nl, ns


def q78(ventes, livrees, ids, poids, min_cmd, out):
    print(f"\nQ78 - Score multicritère des vendeurs (poids ventes/logistique/satisfaction = {poids})")
    c = composantes(ventes, livrees, min_cmd)
    c["score"], c["n_ventes"], c["n_logistique"], c["n_satisfaction"] = calculer_score(c, poids)
    c["rang"] = c.score.rank(ascending=False, method="min").astype(int)
    c = c.sort_values("rang")
    c["segment"] = pd.cut(c.score.rank(pct=True), [0, 0.2, 0.8, 1.0], labels=["à surveiller", "standard", "performant"])
    if ids is not None:
        c = c.merge(ids, on="vendeur_key", how="left")
    ecrire(c, out, "q78_score_vendeurs.csv")
    noter("Vendeurs classés (seuil de commandes livrées)", f"{len(c)} sur {ventes.vendeur_key.nunique()}")
    noter("Part du GMV couverte par les vendeurs classés", f"{c.gmv.sum() / ventes.price.sum() * 100:.1f} %")
    noter("Score moyen ; écart type", f"{c.score.mean():.1f} ; {c.score.std():.1f}")
    noter("Corrélation de Spearman entre les trois composantes (ventes-logistique ; ventes-satisfaction ; logistique-satisfaction)",
          " ; ".join(f"{c[[a, b]].corr(method='spearman').iloc[0, 1]:.2f}" for a, b in
                     (("n_ventes", "n_logistique"), ("n_ventes", "n_satisfaction"), ("n_logistique", "n_satisfaction"))))
    top = c.head(10)
    noter("Top 3 vendeurs (clé : score)", "; ".join(f"{r.vendeur_key}: {r.score:.1f}" for r in top.head(3).itertuples()))

    fig, ax = plt.subplots(figsize=(6.5, 5))
    sc = ax.scatter(c.gmv, c.score_moyen, c=c.score, s=14, cmap="viridis", alpha=0.8)
    ax.set_xscale("log")
    ax.set_xlabel("GMV du vendeur (BRL, échelle log)")
    ax.set_ylabel("Score moyen de satisfaction")
    ax.set_title("Vendeurs classés : ventes, satisfaction et score global")
    fig.colorbar(sc, ax=ax, label="Score vendeur (0-100)")
    style(ax)
    figure(out, "fig_q78_score_vendeurs.png", fig)
    return c


# ---------------------------------------------------------------- Q79

def q79(c, poids, out):
    print("\nQ79 - Sensibilité du classement aux pondérations et à la normalisation")
    base_score, *_ = calculer_score(c, poids)
    base_rang = base_score.rank(ascending=False, method="average")
    top_n = max(10, int(round(len(c) * 0.10)))
    base_top = set(c.vendeur_key[base_rang <= top_n])

    grille = [(a / 10, b / 10, (10 - a - b) / 10) for a in range(0, 11) for b in range(0, 11 - a)]
    lignes, rangs = [], {}
    for w in grille:
        sc, *_ = calculer_score(c, w)
        r = sc.rank(ascending=False, method="average")
        rangs[w] = r
        top = set(c.vendeur_key[r <= top_n])
        lignes.append({"w_ventes": w[0], "w_logistique": w[1], "w_satisfaction": w[2],
                       "spearman_vs_base": base_rang.corr(r, method="spearman"),
                       "recouvrement_top": len(top & base_top) / top_n})
    sens = pd.DataFrame(lignes)
    ecrire(sens, out, "q79_sensibilite_poids.csv")
    noter(f"Scénarios de poids testés (pas de 0,1) ; taille du top", f"{len(grille)} ; {top_n}")
    noter("Spearman vs classement de base : minimum ; médiane",
          f"{sens.spearman_vs_base.min():.2f} ; {sens.spearman_vs_base.median():.2f}")
    noter("Recouvrement du top, médian ; minimum",
          f"{sens.recouvrement_top.median() * 100:.0f} % ; {sens.recouvrement_top.min() * 100:.0f} %")
    # scénarios proches de la base (chaque poids à ± 0,1)
    proche = sens[(sens.w_ventes.sub(poids[0]).abs() <= 0.1 + 1e-9) &
                  (sens.w_logistique.sub(poids[1]).abs() <= 0.1 + 1e-9) &
                  (sens.w_satisfaction.sub(poids[2]).abs() <= 0.1 + 1e-9)]
    noter("Scénarios à ± 0,1 de la base : Spearman minimum ; recouvrement du top minimum",
          f"{proche.spearman_vs_base.min():.2f} ; {proche.recouvrement_top.min() * 100:.0f} %")

    # un critère à 100 % : mesure de la contribution propre de chaque axe
    axes = {"ventes seules": (1, 0, 0), "logistique seule": (0, 1, 0), "satisfaction seule": (0, 0, 1),
            "poids égaux": (1 / 3, 1 / 3, 1 / 3)}
    ex = []
    for nom, w in axes.items():
        sc, *_ = calculer_score(c, w)
        ex.append({"scenario": nom, "spearman_vs_base": base_rang.corr(sc.rank(ascending=False), method="spearman")})
    ecrire(pd.DataFrame(ex), out, "q79_scenarios_extremes.csv")

    # normalisation
    nm = []
    for m in ("rank", "minmax", "zscore_log"):
        sc, *_ = calculer_score(c, poids, m)
        r = sc.rank(ascending=False, method="average")
        nm.append({"normalisation": m, "spearman_vs_base": base_rang.corr(r, method="spearman"),
                   "recouvrement_top": len(set(c.vendeur_key[r <= top_n]) & base_top) / top_n})
    nm = pd.DataFrame(nm)
    ecrire(nm, out, "q79_sensibilite_normalisation.csv")
    noter("Normalisation min-max winsorisé : Spearman ; recouvrement du top",
          f"{nm.loc[nm.normalisation == 'minmax', 'spearman_vs_base'].iloc[0]:.2f} ; "
          f"{nm.loc[nm.normalisation == 'minmax', 'recouvrement_top'].iloc[0] * 100:.0f} %")

    # stabilité individuelle
    R = pd.DataFrame(rangs)
    est = pd.DataFrame({"vendeur_key": c.vendeur_key.values, "rang_base": base_rang.values,
                        "rang_min": R.min(axis=1).values, "rang_max": R.max(axis=1).values,
                        "rang_ecart_type": R.std(axis=1).values})
    est["amplitude"] = est.rang_max - est.rang_min
    est = est.sort_values("rang_base")
    ecrire(est, out, "q79_stabilite_vendeurs.csv")
    stables = est[est.rang_base <= top_n]
    noter("Vendeurs du top de base dont l'amplitude de rang reste < 20 % de l'effectif",
          f"{(stables.amplitude < 0.2 * len(c)).mean() * 100:.0f} %")

    fig, axes_ = plt.subplots(1, 2, figsize=(10, 4))
    axes_[0].hist(sens.spearman_vs_base, bins=20, color=BLUE)
    axes_[0].axvline(sens.spearman_vs_base.median(), ls="--", color=ORANGE)
    axes_[0].set_xlabel("Spearman entre le classement de base et chaque scénario")
    axes_[0].set_ylabel("Nombre de scénarios de poids")
    axes_[0].set_title("Sensibilité aux pondérations")
    axes_[1].scatter(est.rang_base, est.rang_ecart_type, s=8, color=GREY)
    axes_[1].set_xlabel("Rang de base")
    axes_[1].set_ylabel("Écart type du rang sur les scénarios")
    axes_[1].set_title("Stabilité du rang par vendeur")
    for ax in axes_:
        style(ax)
    figure(out, "fig_q79_sensibilite.png", fig)


# ---------------------------------------------------------------- Q80

def q80(paiements, commandes, out):
    print("\nQ80 - Moyens de paiement et mensualités")
    p = paiements.copy()
    tot = p.payment_value.sum()
    t = p.groupby("payment_type").agg(sequences=("order_id", "size"), commandes=("order_id", "nunique"),
                                      montant=("payment_value", "sum"),
                                      mensualites_moy=("payment_installments", "mean")).reset_index()
    t["part_montant"] = t.montant / tot
    t["part_commandes"] = t.commandes / p.order_id.nunique()
    t = t.sort_values("montant", ascending=False)
    ecrire(t, out, "q80_repartition_moyens.csv")        # indicateur 58
    noter("Répartition des montants par moyen",
          "; ".join(f"{r.payment_type} {r.part_montant * 100:.1f} %" for r in t.itertuples()))
    cc = p[p.payment_type == "credit_card"]
    noter("Carte de crédit : mensualités moyennes ; part des séquences à plus d'une mensualité",
          f"{cc.payment_installments.mean():.2f} ; {(cc.payment_installments > 1).mean() * 100:.1f} %")

    # grain commande : montant total et moyen principal (le plus gros montant)
    prin = (p.sort_values("payment_value", ascending=False).drop_duplicates("order_id")
            [["order_id", "payment_type"]].rename(columns={"payment_type": "moyen_principal"}))
    o = p.groupby("order_id").agg(montant=("payment_value", "sum"), nb_moyens=("payment_type", "nunique"),
                                  mensualites_max=("payment_installments", "max")).reset_index().merge(prin, on="order_id")
    o = o.merge(commandes[["order_id", "etat_client"]], on="order_id", how="left")
    noter("Commandes payées avec plusieurs moyens", f"{(o.nb_moyens > 1).mean() * 100:.1f} %")

    bornes = [0, 50, 100, 200, 500, 1000, 1e9]
    lib = ["<50", "50-100", "100-200", "200-500", "500-1000", ">1000"]
    o["tranche_montant"] = pd.cut(o.montant, bornes, labels=lib, right=False)
    tm = (o.groupby("tranche_montant", observed=True)
          .agg(commandes=("order_id", "size"), montant_moy=("montant", "mean"), mensualites_moy=("mensualites_max", "mean"),
               part_plusieurs_mensualites=("mensualites_max", lambda s: (s > 1).mean())).reset_index())
    cr = pd.crosstab(o.tranche_montant, o.moyen_principal, normalize="index")
    tm = tm.merge(cr.add_prefix("part_").reset_index(), on="tranche_montant")
    ecrire(tm, out, "q80_par_tranche_montant.csv")
    noter("Mensualités moyennes : tranche < 50 ; tranche > 1000",
          f"{tm.mensualites_moy.iloc[0]:.2f} ; {tm.mensualites_moy.iloc[-1]:.2f}")

    oe = o[o.etat_client.notna() & (o.etat_client != "XX")]
    te = (oe.groupby("etat_client").agg(commandes=("order_id", "size"), montant_moy=("montant", "mean"),
                                        mensualites_moy=("mensualites_max", "mean"),
                                        part_plusieurs_mensualites=("mensualites_max", lambda s: (s > 1).mean())))
    te = te.join(pd.crosstab(oe.etat_client, oe.moyen_principal, normalize="index").add_prefix("part_"))
    te = te[te.commandes >= MIN_ETAT].reset_index().sort_values("mensualites_moy", ascending=False)
    ecrire(te, out, "q80_par_etat.csv")
    noter("États aux mensualités moyennes les plus élevées / les plus faibles",
          f"{te.iloc[0].etat_client} ({te.iloc[0].mensualites_moy:.2f}) / {te.iloc[-1].etat_client} ({te.iloc[-1].mensualites_moy:.2f})")
    if "part_boleto" in te.columns:
        b = te.sort_values("part_boleto", ascending=False).iloc[0]
        noter("État avec la plus forte part de boleto", f"{b.etat_client} ({b.part_boleto * 100:.1f} %)")

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    cr.plot(kind="bar", stacked=True, ax=axes[0], width=0.8)
    axes[0].set_ylabel("Part des commandes")
    axes[0].set_xlabel("Tranche de montant de la commande (BRL)")
    axes[0].set_title("Moyen principal par tranche de montant")
    axes[0].legend(frameon=False, fontsize=7)
    axes[0].tick_params(axis="x", rotation=30)
    axes[1].bar(tm.tranche_montant.astype(str), tm.mensualites_moy, color=ORANGE)
    axes[1].set_ylabel("Mensualités moyennes (max par commande)")
    axes[1].set_xlabel("Tranche de montant de la commande (BRL)")
    axes[1].set_title("Mensualités selon le montant")
    axes[1].tick_params(axis="x", rotation=30)
    for ax in axes:
        style(ax)
    figure(out, "fig_q80_paiements.png", fig)


# ---------------------------------------------------------------- Q81

def q81(ventes, paiements, commandes, out):
    print("\nQ81 - Rapprochement financier au grain commande")
    a = ventes.groupby("order_id").agg(prix=("price", "sum"), transport=("freight_value", "sum")).reset_index()
    a["articles_transport"] = a.prix + a.transport
    pa = paiements.groupby("order_id").agg(
        paiements=("payment_value", "sum"), nb_sequences=("payment_sequential", "size"),
        mensualites_max=("payment_installments", "max"),
        a_voucher=("payment_type", lambda s: (s == "voucher").any()),
        a_carte=("payment_type", lambda s: (s == "credit_card").any()),
        a_boleto=("payment_type", lambda s: (s == "boleto").any()),
        a_debit=("payment_type", lambda s: (s == "debit_card").any())).reset_index()
    prin = (paiements.sort_values("payment_value", ascending=False).drop_duplicates("order_id")
            [["order_id", "payment_type"]].rename(columns={"payment_type": "moyen_principal"}))
    r = (commandes[["order_id", "order_status", "etat_client"]]
         .merge(a, on="order_id", how="left").merge(pa, on="order_id", how="left").merge(prin, on="order_id", how="left"))
    r = r[~r.order_status.isin(["canceled", "unavailable"]) | r.paiements.notna() | r.prix.notna()]
    r["ecart"] = r.paiements - r.articles_transport
    r["categorie"] = np.select(
        [r.paiements.isna() & r.prix.notna(), r.prix.isna() & r.paiements.notna(),
         r.prix.isna() & r.paiements.isna(), r.ecart.abs() <= TOL + 1e-9, r.ecart > 0],
        ["articles sans paiement", "paiement sans article", "aucun", "équilibré", "paiements > articles+transport"],
        default="paiements < articles+transport")
    s = r.groupby("categorie").agg(commandes=("order_id", "size"), ecart_net=("ecart", "sum"),
                                   ecart_abs=("ecart", lambda x: x.abs().sum())).reset_index()
    s["part_commandes"] = s.commandes / s.commandes.sum()
    ecrire(s, out, "q81_synthese_rapprochement.csv")                # indicateur 59
    both = r[r.prix.notna() & r.paiements.notna()]
    noter("Commandes avec articles et paiements (statuts valides)", len(both))
    noter("Part équilibrée (écart <= 0,01 BRL)", f"{(both.ecart.abs() <= TOL + 1e-9).mean() * 100:.2f} %")
    noter("Somme des paiements ; somme articles + transport (BRL)",
          f"{both.paiements.sum():,.2f} ; {both.articles_transport.sum():,.2f}")
    noter("Écart net (BRL) ; en % du montant articles + transport",
          f"{both.ecart.sum():,.2f} ; {both.ecart.sum() / both.articles_transport.sum() * 100:.3f} %")
    noter("Articles sans paiement ; paiements sans article",
          f"{int((r.categorie == 'articles sans paiement').sum())} ; {int((r.categorie == 'paiement sans article').sum())}")

    ec = both[both.ecart.abs() > TOL + 1e-9].copy()
    ec["ecart_pct"] = ec.ecart / ec.articles_transport
    ecrire(ec.sort_values("ecart", key=lambda x: x.abs(), ascending=False).head(100), out, "q81_top100_ecarts.csv")
    noter("Commandes en écart ; écart médian (BRL) ; écart maximal en valeur absolue",
          f"{len(ec)} ; {ec.ecart.median():.2f} ; {ec.ecart.abs().max():.2f}")

    # hypothèse : intérêts des mensualités (carte de crédit avec plus d'une mensualité)
    both = both.copy()
    both["ecart_positif"] = both.ecart > TOL
    both["groupe"] = np.select([both.mensualites_max > 1, both.mensualites_max == 1], ["plusieurs mensualités", "1 mensualité"],
                               default="inconnu")
    h = both.groupby("groupe").agg(commandes=("order_id", "size"), part_ecart_positif=("ecart_positif", "mean"),
                                   ecart_moyen=("ecart", "mean")).reset_index()
    ecrire(h, out, "q81_ecart_selon_mensualites.csv")
    noter("Part d'écarts positifs : 1 mensualité ; plusieurs mensualités",
          " ; ".join(f"{r_.groupe} {r_.part_ecart_positif * 100:.2f} %" for r_ in h.itertuples()))
    m = both.groupby("moyen_principal").agg(commandes=("order_id", "size"), part_ecart=("ecart", lambda x: (x.abs() > TOL).mean()),
                                            ecart_net=("ecart", "sum")).reset_index().sort_values("ecart_net", ascending=False)
    ecrire(m, out, "q81_ecart_selon_moyen.csv")
    noter("Moyen principal avec le plus d'écart net", f"{m.iloc[0].moyen_principal} ({m.iloc[0].ecart_net:,.2f} BRL)")
    v = both.groupby("a_voucher").agg(commandes=("order_id", "size"), part_ecart=("ecart", lambda x: (x.abs() > TOL).mean())).reset_index()
    ecrire(v, out, "q81_ecart_selon_voucher.csv")
    noter("Part de commandes en écart : sans voucher ; avec voucher",
          " ; ".join(f"{x.part_ecart * 100:.2f} %" for x in v.itertuples()))
    ep = (both[both.ecart.abs() > TOL].groupby("etat_client").size().div(both.groupby("etat_client").size()).dropna())
    ecrire(ep.rename("part_ecart").reset_index(), out, "q81_ecart_par_etat.csv")

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].hist(ec.ecart.clip(-100, 100), bins=60, color=BLUE)
    axes[0].set_xlabel("Écart paiements - (articles + transport), BRL (tronqué à ±100)")
    axes[0].set_ylabel("Commandes en écart")
    axes[0].set_title("Distribution des écarts")
    axes[1].bar(h.groupe, h.part_ecart_positif * 100, color=ORANGE)
    axes[1].set_ylabel("Commandes avec paiements > articles + transport (%)")
    axes[1].set_title("Écart positif selon les mensualités")
    for ax in axes:
        style(ax)
    figure(out, "fig_q81_rapprochement.png", fig)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("OLIST_DB"), help="URL PostgreSQL (ou variable OLIST_DB)")
    ap.add_argument("--out", default=str(ETL_DIR.parent / "resultats" / "partie10"), help="dossier des résultats")
    ap.add_argument("--table-paiements", default="clean_final.payments", help="table des séquences de paiement")
    ap.add_argument("--min-commandes", type=int, default=30, help="commandes livrées minimum pour classer un vendeur")
    ap.add_argument("--w-ventes", type=float, default=0.4)
    ap.add_argument("--w-logistique", type=float, default=0.3)
    ap.add_argument("--w-satisfaction", type=float, default=0.3)
    a = ap.parse_args()
    if not a.db:
        sys.exit("Indiquez --db ou la variable d'environnement OLIST_DB")
    poids = (a.w_ventes, a.w_logistique, a.w_satisfaction)
    if abs(sum(poids) - 1) > 1e-9:
        sys.exit("Les trois poids doivent totaliser 1")

    out = Path(a.out)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    url = a.db.replace("+psycopg2", "")
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg2://", 1))
    with engine.connect() as conn:
        if requete(conn, "SELECT to_regclass('dw.fact_ventes') IS NOT NULL AS ok").iloc[0, 0] is False:
            sys.exit("Le schéma dw est vide : lancez d'abord python etl/charger_dw.py")
        ventes, livrees, paiements, commandes, ids = charger(conn, a.table_paiements)
    noter("Lignes de ventes (hors statuts exclus) ; commandes livrées ; séquences de paiement",
          f"{len(ventes)} ; {len(livrees)} ; {len(paiements)}")
    q77(ventes, ids, out)
    c = q78(ventes, livrees, ids, poids, a.min_commandes, out)
    q79(c, poids, out)
    q80(paiements, commandes, out)
    q81(ventes, paiements, commandes, out)

    ecrire(pd.DataFrame(RESUME), out, "resume_partie10.csv")
    print(f"\nTerminé -> {out}\nQ82 : rédigez les recommandations (vendeurs et paiements) à partir de resume_partie10.csv.")


if __name__ == "__main__":
    main()
