#!/usr/bin/env python3
"""Partie 11 (Q83 à Q86) : simulation et analyse prédictive du GMV, calculée sur le Data Warehouse (schéma dw).

    python etl/analyse_partie11.py --db postgresql://postgres:MOT_DE_PASSE@localhost:5432/olist_dw

  Q83  série mensuelle du GMV sur les mois complets (2017-01 à 2018-08)
  Q84  prévision (tendance log-linéaire) contre référence naïve, test chronologique, MAE et RMSE
  Q85  trois scénarios What-if (commandes x panier moyen) sur les 6 mois suivant août 2018
  Q86  hypothèses et limites : à rédiger dans docs/partie11.md à partir des résultats

Choix méthodologiques (à citer dans le rapport) :
  - GMV = somme de price (hors transport), tous statuts, comme l'indicateur 35. Date = date d'achat.
  - Fenêtre exploitable : 2017-01 à 2018-08 (20 mois), voir docs/dim_date.md.
  - Test chronologique : entraînement sur les 14 premiers mois, test sur les 6 derniers (mars à août 2018).
    On ne mélange jamais passé et futur : le modèle ne voit pas les mois qu'il doit prévoir.
  - Modèle : tendance log-linéaire (droite sur log(GMV)), la même formule que Q60, mais ici entraînée
    sur une partie des données seulement.
  - Référence naïve : le mois prochain = le dernier mois observé.
  - Deux évaluations : (a) horizon de 6 mois d'un coup (une seule prévision, comme pour les scénarios) ;
    (b) glissante, un mois à la fois (le modèle est ré-entraîné chaque mois avec les mois déjà connus).
  - Scénarios : GMV = commandes x panier moyen. Base = modèle gagnant de (a), ré-entraîné sur les 20 mois,
    appliqué au nombre de commandes ; panier moyen = moyenne des 6 derniers mois.

Sorties : resultats/partie11/*.csv (séparateur « ; », décimale « , ») et resultats/partie11/figures/*.png.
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
DEBUT, FIN = "2017-01", "2018-08"
MOIS = [str(p) for p in pd.period_range(DEBUT, FIN, freq="M")]
BLUE, ORANGE, GREY, GREEN, RED = "#2F5D8A", "#E08A2E", "#8A8A8A", "#2E7D32", "#B03A2E"
RESUME = []

# Scénarios : (nom, variation des commandes, variation du panier moyen)
SCENARIOS = [("pessimiste", -0.10, -0.05), ("central", 0.0, 0.0), ("optimiste", 0.10, 0.05)]


# ---------------------------------------------------------------- outils

def requete(conn, sql, **params):
    return pd.read_sql(text(sql), conn, params=params)


def ecrire(df, dossier, nom):
    df.to_csv(dossier / nom, sep=";", decimal=",", index=False, encoding="utf-8-sig")


def noter(mesure, valeur):
    RESUME.append({"mesure": mesure, "valeur": valeur})
    print(f"  {mesure} : {valeur}")


def prevoir_naif(y_train, h):
    """Référence naïve : la dernière valeur observée, répétée h fois."""
    return np.repeat(y_train[-1], h)


def prevoir_loglin(y_train, h):
    """Tendance log-linéaire : droite sur log(y) selon le rang du mois, prolongée de h mois."""
    t = np.arange(len(y_train))
    pente, origine = np.polyfit(t, np.log(y_train), 1)
    futur = np.arange(len(y_train), len(y_train) + h)
    return np.exp(origine + pente * futur), pente


def metriques(reel, prevu):
    reel, prevu = np.asarray(reel, float), np.asarray(prevu, float)
    err = prevu - reel
    return {"MAE": np.mean(np.abs(err)),
            "RMSE": np.sqrt(np.mean(err ** 2)),
            "MAPE_%": np.mean(np.abs(err) / reel) * 100,
            "biais_moyen": np.mean(err)}          # > 0 : le modèle surestime en moyenne


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)


# ---------------------------------------------------------------- Q83

def q83(conn, out):
    print("\nQ83 - Série mensuelle du GMV (mois complets)")
    s = requete(conn, """
        SELECT d.annee_mois,
               sum(v.price)                              AS gmv,
               count(DISTINCT v.order_id)                AS commandes,
               sum(v.price) / count(DISTINCT v.order_id) AS panier_moyen
        FROM dw.fact_ventes v
        JOIN dw.dim_date d ON d.date_key = v.date_achat_key
        WHERE d.annee_mois BETWEEN :d AND :f
        GROUP BY 1 ORDER BY 1""", d=DEBUT, f=FIN)
    if list(s["annee_mois"]) != MOIS:
        sys.exit(f"Q83 : {len(s)} mois trouvés, {len(MOIS)} attendus ({DEBUT} à {FIN}). Vérifiez le chargement du DW.")
    ecrire(s, out, "q83_serie_mensuelle_gmv.csv")
    noter("Mois dans la série", f"{len(s)} ({DEBUT} à {FIN})")
    noter("GMV total de la série (BRL)", round(s["gmv"].sum(), 2))
    noter("Premier et dernier mois : GMV (BRL)", f"{s.gmv.iloc[0]:.0f} puis {s.gmv.iloc[-1]:.0f}")

    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(s["annee_mois"], s["gmv"] / 1e3, marker="o", color=BLUE)
    ax.set_ylabel("GMV (milliers de BRL)")
    ax.set_title("Série mensuelle du GMV (mois complets)")
    ax.tick_params(axis="x", rotation=60)
    style(ax)
    fig.tight_layout()
    fig.savefig(out / "figures" / "fig_q83_serie_gmv.png", dpi=200)
    plt.close(fig)
    return s


# ---------------------------------------------------------------- Q84

def q84(s, out, n_test):
    print(f"\nQ84 - Prévision contre référence naïve (test : {n_test} derniers mois)")
    y = s["gmv"].to_numpy(float)
    n = len(y)
    n_train = n - n_test
    mois_test = s["annee_mois"].iloc[n_train:].tolist()
    noter("Entraînement", f"{s.annee_mois.iloc[0]} à {s.annee_mois.iloc[n_train - 1]} ({n_train} mois)")
    noter("Test", f"{mois_test[0]} à {mois_test[-1]} ({n_test} mois)")

    # (a) horizon complet : une seule prévision de n_test mois, sans jamais revoir les données du test
    reel = y[n_train:]
    p_naif = prevoir_naif(y[:n_train], n_test)
    p_loglin, pente = prevoir_loglin(y[:n_train], n_test)
    noter("Croissance mensuelle estimée sur l'entraînement (%)", round((np.exp(pente) - 1) * 100, 1))
    det = pd.DataFrame({"mois": mois_test, "reel": reel, "naif": p_naif, "loglineaire": p_loglin})
    det["erreur_naif"] = det["naif"] - det["reel"]
    det["erreur_loglineaire"] = det["loglineaire"] - det["reel"]
    ecrire(det, out, "q84_prevision_horizon_complet.csv")
    m_a = {"naïf": metriques(reel, p_naif), "log-linéaire": metriques(reel, p_loglin)}

    # (b) glissante : un mois à la fois, le modèle est ré-entraîné avec tous les mois déjà connus
    g_naif, g_loglin = [], []
    for i in range(n_train, n):
        g_naif.append(prevoir_naif(y[:i], 1)[0])
        g_loglin.append(prevoir_loglin(y[:i], 1)[0][0])
    m_b = {"naïf": metriques(reel, g_naif), "log-linéaire": metriques(reel, g_loglin)}
    ecrire(pd.DataFrame({"mois": mois_test, "reel": reel, "naif": g_naif, "loglineaire": g_loglin}),
           out, "q84_prevision_glissante.csv")

    lignes = []
    for evaluation, m in (("horizon complet (6 mois d'un coup)", m_a), ("glissante (1 mois à la fois)", m_b)):
        for modele, v in m.items():
            lignes.append({"evaluation": evaluation, "modele": modele, **v})
    res = pd.DataFrame(lignes)
    ecrire(res, out, "q84_metriques.csv")
    for r in res.itertuples():
        noter(f"{r.evaluation} - {r.modele}",
              f"MAE {r.MAE:,.0f} ; RMSE {r.RMSE:,.0f} ; MAPE {r._5:.1f} % ; biais {r.biais_moyen:+,.0f}".replace(",", " "))

    gagnant = min(m_a, key=lambda k: m_a[k]["RMSE"])
    noter("Meilleur modèle sur l'horizon complet (RMSE le plus bas)", gagnant)
    noter("Réduction de l'erreur RMSE par rapport au naïf (%)",
          round((1 - m_a["log-linéaire"]["RMSE"] / m_a["naïf"]["RMSE"]) * 100, 1))

    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(s["annee_mois"], y / 1e3, marker="o", color=BLUE, label="GMV réel")
    xs = list(range(n_train, n))
    ax.plot(xs, p_naif / 1e3, ls="--", color=GREY, marker="s", label="Référence naïve")
    ax.plot(xs, p_loglin / 1e3, ls="--", color=ORANGE, marker="^", label="Tendance log-linéaire")
    ax.axvline(n_train - 0.5, color=RED, lw=1)
    ax.text(n_train - 0.4, ax.get_ylim()[1] * 0.95, "début du test", color=RED, fontsize=8, va="top")
    ax.set_xticks(range(n))
    ax.set_xticklabels(s["annee_mois"], rotation=60)
    ax.set_ylabel("GMV (milliers de BRL)")
    ax.set_title("Prévision sur la période de test (modèle entraîné jusqu'à la ligne rouge)")
    ax.legend(frameon=False)
    style(ax)
    fig.tight_layout()
    fig.savefig(out / "figures" / "fig_q84_prevision_test.png", dpi=200)
    plt.close(fig)
    return gagnant


# ---------------------------------------------------------------- Q85

def q85(s, out, gagnant, horizon):
    print(f"\nQ85 - Scénarios What-if sur {horizon} mois après {FIN}")
    cmd = s["commandes"].to_numpy(float)
    panier = float(s["panier_moyen"].tail(6).mean())
    if gagnant == "log-linéaire":
        base_cmd, _ = prevoir_loglin(cmd, horizon)
    else:
        base_cmd = prevoir_naif(cmd, horizon)
    mois_futurs = [str(p) for p in pd.period_range(pd.Period(FIN, "M") + 1, periods=horizon, freq="M")]
    noter("Modèle de base pour les commandes", gagnant)
    noter("Panier moyen de base : moyenne des 6 derniers mois (BRL)", round(panier, 2))

    lignes = []
    for nom, d_cmd, d_pan in SCENARIOS:
        for m, c in zip(mois_futurs, base_cmd):
            c2, p2 = c * (1 + d_cmd), panier * (1 + d_pan)
            lignes.append({"scenario": nom, "mois": m, "commandes": c2, "panier_moyen": p2, "gmv": c2 * p2,
                           "variation_commandes": d_cmd, "variation_panier": d_pan})
    sc = pd.DataFrame(lignes)
    ecrire(sc, out, "q85_scenarios_mensuels.csv")

    tot = (sc.groupby("scenario", sort=False)
           .agg(commandes=("commandes", "sum"), gmv=("gmv", "sum"),
                variation_commandes=("variation_commandes", "first"), variation_panier=("variation_panier", "first"))
           .reset_index())
    central = float(tot.loc[tot.scenario == "central", "gmv"].iloc[0])
    tot["ecart_vs_central_%"] = (tot["gmv"] / central - 1) * 100
    ecrire(tot, out, "q85_scenarios_synthese.csv")
    for r in tot.itertuples():
        noter(f"Scénario {r.scenario} (commandes {r.variation_commandes:+.0%}, panier {r.variation_panier:+.0%})",
              f"GMV {horizon} mois = {r.gmv:,.0f} BRL ({r._6:+.1f} % vs central)".replace(",", " "))

    # contrôle : l'effet combiné est bien (1+a)(1+b)-1, pas la somme a+b
    pes = tot.loc[tot.scenario == "pessimiste", "ecart_vs_central_%"].iloc[0]
    noter("Contrôle effet combiné pessimiste : attendu (0,90 x 0,95 - 1) en %", f"{(0.9 * 0.95 - 1) * 100:.1f} contre {pes:.1f}")

    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(s["annee_mois"].tail(8), s["gmv"].tail(8) / 1e3, marker="o", color=BLUE, label="GMV réel")
    xs0 = len(s["annee_mois"].tail(8)) - 1
    couleurs = {"pessimiste": RED, "central": GREY, "optimiste": GREEN}
    for nom, _, _ in SCENARIOS:
        d = sc[sc.scenario == nom]
        ax.plot(range(xs0 + 1, xs0 + 1 + horizon), d["gmv"] / 1e3, ls="--", marker="o", color=couleurs[nom], label=nom)
    ax.set_xticks(range(xs0 + 1 + horizon))
    ax.set_xticklabels(list(s["annee_mois"].tail(8)) + mois_futurs, rotation=60)
    ax.set_ylabel("GMV (milliers de BRL)")
    ax.set_title("Trois scénarios What-if du GMV")
    ax.legend(frameon=False)
    style(ax)
    fig.tight_layout()
    fig.savefig(out / "figures" / "fig_q85_scenarios.png", dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("OLIST_DB"), help="URL PostgreSQL (ou variable OLIST_DB)")
    ap.add_argument("--out", default=str(ETL_DIR.parent / "resultats" / "partie11"), help="dossier des résultats")
    ap.add_argument("--mois-test", type=int, default=6, help="nombre de mois gardés pour le test")
    ap.add_argument("--horizon", type=int, default=6, help="nombre de mois des scénarios What-if")
    a = ap.parse_args()
    if not a.db:
        sys.exit("Indiquez --db ou la variable d'environnement OLIST_DB")

    out = Path(a.out)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    url = a.db.replace("+psycopg2", "")
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg2://", 1))
    with engine.connect() as conn:
        if requete(conn, "SELECT to_regclass('dw.fact_ventes') IS NOT NULL AS ok").iloc[0, 0] is False:
            sys.exit("Le schéma dw est vide : lancez d'abord python etl/charger_dw.py")
        s = q83(conn, out)
    gagnant = q84(s, out, a.mois_test)
    q85(s, out, gagnant, a.horizon)

    ecrire(pd.DataFrame(RESUME), out, "resume_partie11.csv")
    print(f"\nTerminé -> {out}")


if __name__ == "__main__":
    main()