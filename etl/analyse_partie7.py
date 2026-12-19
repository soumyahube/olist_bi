#!/usr/bin/env python3
"""Partie 7 (Q60 à Q64) : analyse commerciale et produits, calculée sur le Data Warehouse (schéma dw).

    python etl/analyse_partie7.py --db postgresql://postgres:MOT_DE_PASSE@localhost:5432/olist_dw

  Q60  GMV mensuel, MoM, YoY sur périodes comparables (janvier-août 2017 vs 2018), saisonnalité
  Q61  contribution des catégories et produits à la croissance, analyse de Pareto
  Q62  classification ABC-XYZ (produits et catégories)
  Q63  associations catégories / produits : support, confiance, lift
  Q64  candidats de vente croisée (à interpréter ensuite dans docs/partie7.md)

Choix méthodologiques (à citer dans le rapport) :
  - GMV = somme de price (hors transport), tous statuts, comme l'indicateur 35. Une colonne « hors annulées » est ajoutée.
  - Fenêtre exploitable : 2017-01 à 2018-08 (voir docs/dim_date.md : 2016 quasi vide, septembre-octobre 2018 incomplets).
  - Périodes comparables : janvier-août 2017 contre janvier-août 2018 (les seuls mois présents deux années de suite).
  - Dates = date d'achat de la commande.

Sorties : resultats/partie7/*.csv (séparateur « ; », décimale « , ») et resultats/partie7/figures/*.png.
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
BLUE, ORANGE, GREY = "#2F5D8A", "#E08A2E", "#8A8A8A"
RESUME = []


# ---------------------------------------------------------------- outils

def requete(conn, sql, **params):
    return pd.read_sql(text(sql), conn, params=params)


def ecrire(df, dossier, nom):
    df.to_csv(dossier / nom, sep=";", decimal=",", index=False, encoding="utf-8-sig")


def noter(mesure, valeur):
    RESUME.append({"mesure": mesure, "valeur": valeur})
    print(f"  {mesure} : {valeur}")


def classe_abc(serie, a=0.80, b=0.95):
    """Classe A/B/C d'une série triée par ordre décroissant, d'après la part cumulée AVANT l'élément."""
    part = serie / serie.sum()
    avant = part.cumsum() - part
    return np.where(avant < a, "A", np.where(avant < b, "B", "C"))


def classe_xyz(m, x=0.5, y=1.0):
    """m : lignes = éléments, colonnes = mois. Coefficient de variation de la demande mensuelle (mois à 0 inclus)."""
    cv = m.std(axis=1, ddof=0) / m.mean(axis=1)
    return cv, np.where(cv <= x, "X", np.where(cv <= y, "Y", "Z"))


def nom_figure(dossier, nom):
    return dossier / "figures" / nom


# ---------------------------------------------------------------- Q60

def q60(conn, out):
    print("\nQ60 - GMV, périodes comparables, saisonnalité")
    mens = requete(conn, """
        SELECT d.annee_mois, d.annee, d.mois,
               sum(v.price)                                             AS gmv,
               sum(v.price) FILTER (WHERE NOT s.est_exclu_gmv)          AS gmv_hors_annulees,
               count(DISTINCT v.order_id)                               AS commandes,
               count(*)                                                 AS articles,
               sum(v.price) / count(DISTINCT v.order_id)                AS panier_moyen
        FROM dw.fact_ventes v
        JOIN dw.dim_date d ON d.date_key = v.date_achat_key
        JOIN dw.dim_statut_commande s ON s.statut_key = v.statut_key
        GROUP BY 1, 2, 3 ORDER BY 1""")
    w = mens[(mens.annee_mois >= DEBUT) & (mens.annee_mois <= FIN)].reset_index(drop=True)
    if len(w) != len(MOIS):
        sys.exit(f"Q60 : {len(w)} mois trouvés entre {DEBUT} et {FIN}, {len(MOIS)} attendus. Vérifiez le chargement du DW.")
    w["mom"] = w["gmv"].pct_change()
    w["yoy"] = w["gmv"] / w["gmv"].shift(12) - 1
    ecrire(w, out, "q60_gmv_mensuel.csv")

    # périodes comparables : janvier-août
    p = w[w.mois <= 8].pivot(index="mois", columns="annee", values="gmv")
    p.columns = ["gmv_2017", "gmv_2018"]
    p["yoy"] = p["gmv_2018"] / p["gmv_2017"] - 1
    p = p.reset_index()
    ecrire(p, out, "q60_yoy_jan_aout.csv")
    g17, g18 = p.gmv_2017.sum(), p.gmv_2018.sum()
    noter("GMV janvier-août 2017 (BRL)", round(g17, 2))
    noter("GMV janvier-août 2018 (BRL)", round(g18, 2))
    noter("Croissance janvier-août 2018 vs 2017 (%)", round((g18 / g17 - 1) * 100, 1))
    c17 = w[(w.annee == 2017) & (w.mois <= 8)].commandes.sum()
    c18 = w[(w.annee == 2018) & (w.mois <= 8)].commandes.sum()
    noter("Commandes janvier-août : 2017 puis 2018", f"{c17} puis {c18}")
    noter("Panier moyen janvier-août : 2017 puis 2018 (BRL)",
          f"{g17 / c17:.2f} puis {g18 / c18:.2f}")

    # saisonnalité : rapport à une tendance log-linéaire, moyenné par mois calendaire
    t = np.arange(len(w))
    pente, origine = np.polyfit(t, np.log(w["gmv"]), 1)
    w["tendance"] = np.exp(origine + pente * t)
    w["ratio_tendance"] = w["gmv"] / w["tendance"]
    idx = w.groupby("mois")["ratio_tendance"].mean()
    idx = (idx / idx.mean()).rename("indice_saisonnier").reset_index()
    idx["observations"] = idx["mois"].map(w.groupby("mois").size())
    ecrire(idx, out, "q60_indice_saisonnier.csv")
    noter("Croissance mensuelle moyenne de la tendance (%)", round((np.exp(pente) - 1) * 100, 1))
    top = idx.sort_values("indice_saisonnier", ascending=False).iloc[0]
    noter("Mois le plus fort (indice)", f"{int(top.mois)} ({top.indice_saisonnier:.2f})")

    # jours de la semaine, jours fériés, meilleurs jours
    j = requete(conn, """
        SELECT d.date_complete, d.libelle_jour, d.jour_semaine, d.est_ferie, d.annee_mois,
               coalesce(sum(v.price), 0) AS gmv
        FROM dw.dim_date d
        LEFT JOIN dw.fact_ventes v ON v.date_achat_key = d.date_key
        WHERE d.annee_mois BETWEEN :d AND :f
        GROUP BY 1, 2, 3, 4, 5 ORDER BY 1""", d=DEBUT, f=FIN)
    sem = (j.groupby(["jour_semaine", "libelle_jour"])["gmv"].agg(jours="size", gmv_moyen_par_jour="mean")
           .reset_index())
    sem["indice_vs_moyenne"] = sem["gmv_moyen_par_jour"] / j["gmv"].mean()
    ecrire(sem, out, "q60_jours_semaine.csv")
    fer = j.groupby("est_ferie")["gmv"].agg(jours="size", gmv_moyen_par_jour="mean").reset_index()
    ecrire(fer, out, "q60_jours_feries.csv")
    top_j = j.sort_values("gmv", ascending=False).head(10)
    ecrire(top_j, out, "q60_meilleurs_jours.csv")
    noter("Meilleur jour", f"{top_j.iloc[0].date_complete} ({top_j.iloc[0].gmv:.0f} BRL)")

    # figures
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(w["annee_mois"], w["gmv"] / 1e3, marker="o", color=BLUE, label="GMV")
    ax.plot(w["annee_mois"], w["tendance"] / 1e3, ls="--", color=GREY, label="Tendance log-linéaire")
    ax.set_ylabel("GMV (milliers de BRL)")
    ax.set_title("GMV mensuel, janvier 2017 à août 2018")
    ax.tick_params(axis="x", rotation=60)
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(nom_figure(out, "fig_q60_gmv_mensuel.png"), dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    x = np.arange(len(p))
    ax.bar(x - 0.2, p["gmv_2017"] / 1e3, 0.4, color=ORANGE, label="2017")
    ax.bar(x + 0.2, p["gmv_2018"] / 1e3, 0.4, color=BLUE, label="2018")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{int(m):02d}" for m in p["mois"]])
    ax.set_xlabel("Mois")
    ax.set_ylabel("GMV (milliers de BRL)")
    ax.set_title("Périodes comparables : janvier-août 2017 et 2018")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(nom_figure(out, "fig_q60_yoy_jan_aout.png"), dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(idx["mois"].astype(int), idx["indice_saisonnier"], color=BLUE)
    ax.axhline(1, color=GREY, lw=1)
    ax.set_xticks(range(1, 13))
    ax.set_xlabel("Mois calendaire")
    ax.set_ylabel("Indice saisonnier (1 = moyenne)")
    ax.set_title("Saisonnalité du GMV (écart à la tendance)")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(nom_figure(out, "fig_q60_saisonnalite.png"), dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------- Q61

def pareto(df, col, nom):
    d = df.sort_values(col, ascending=False).reset_index(drop=True)
    d["rang"] = d.index + 1
    d["part_gmv"] = d[col] / d[col].sum()
    d["part_cumulee"] = d["part_gmv"].cumsum()
    d["classe_pareto"] = np.where(d["part_cumulee"] - d["part_gmv"] < 0.80, "80 % du GMV", "20 % restants")
    n80 = int((d["part_cumulee"] - d["part_gmv"] < 0.80).sum())
    noter(f"{nom} : nombre pour atteindre 80 % du GMV", f"{n80} sur {len(d)} ({n80 / len(d) * 100:.1f} %)")
    return d


def q61(conn, out):
    print("\nQ61 - Contribution à la croissance et Pareto")
    sql = """
        SELECT {cle} AS element, {cat} AS categorie,
               sum(v.price) AS gmv_total,
               sum(v.price) FILTER (WHERE d.annee_mois BETWEEN '2017-01' AND '2017-08') AS gmv_jan_aout_2017,
               sum(v.price) FILTER (WHERE d.annee_mois BETWEEN '2018-01' AND '2018-08') AS gmv_jan_aout_2018,
               count(*) AS articles, count(DISTINCT v.order_id) AS commandes
        FROM dw.fact_ventes v
        JOIN dw.dim_produit p ON p.produit_key = v.produit_key
        JOIN dw.dim_date d ON d.date_key = v.date_achat_key
        GROUP BY 1, 2"""
    cat = requete(conn, sql.format(cle="p.categorie_en", cat="p.categorie_en")).drop(columns="categorie")
    cat = cat.rename(columns={"element": "categorie"})
    prod = requete(conn, sql.format(cle="p.product_id", cat="p.categorie_en")).rename(columns={"element": "product_id"})

    def croissance(df, cle):
        df = df.fillna({"gmv_jan_aout_2017": 0, "gmv_jan_aout_2018": 0}).copy()
        df["variation"] = df["gmv_jan_aout_2018"] - df["gmv_jan_aout_2017"]
        df["croissance_pct"] = np.where(df["gmv_jan_aout_2017"] > 0, df["variation"] / df["gmv_jan_aout_2017"], np.nan)
        df["contribution_croissance"] = df["variation"] / df["variation"].sum()
        return df.sort_values("variation", ascending=False)

    cat = croissance(cat, "categorie")
    prod = croissance(prod, "product_id")
    ecrire(cat, out, "q61_croissance_categories.csv")
    ecrire(prod.head(100), out, "q61_croissance_produits_top100.csv")
    noter("Variation totale du GMV janvier-août (BRL)", round(cat["variation"].sum(), 2))
    t5 = cat.head(5)
    noter("Top 5 catégories de la croissance (part de la variation totale)",
          "; ".join(f"{r.categorie} {r.contribution_croissance * 100:.1f} %" for r in t5.itertuples()))
    noter("Part de la croissance portée par le top 5 des catégories (%)", round(t5.contribution_croissance.sum() * 100, 1))
    nouveaux = prod[prod.gmv_jan_aout_2017 == 0]
    noter("Part de la variation due aux produits absents de janvier-août 2017 (%)",
          round(nouveaux.variation.sum() / prod.variation.sum() * 100, 1))

    pc = pareto(cat, "gmv_total", "Catégories")
    pp = pareto(prod, "gmv_total", "Produits")
    ecrire(pc, out, "q61_pareto_categories.csv")
    ecrire(pp[["rang", "product_id", "categorie", "gmv_total", "articles", "part_gmv", "part_cumulee", "classe_pareto"]]
           .head(2000), out, "q61_pareto_produits_top2000.csv")

    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.plot(pc["rang"] / len(pc) * 100, pc["part_cumulee"] * 100, color=BLUE, label=f"Catégories ({len(pc)})")
    ax.plot(pp["rang"] / len(pp) * 100, pp["part_cumulee"] * 100, color=ORANGE, label=f"Produits ({len(pp)})")
    ax.axhline(80, color=GREY, ls="--", lw=1)
    ax.set_xlabel("Part des éléments, classés par GMV (%)")
    ax.set_ylabel("Part cumulée du GMV (%)")
    ax.set_title("Courbes de Pareto du GMV")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(nom_figure(out, "fig_q61_pareto.png"), dpi=200)
    plt.close(fig)

    t = cat.head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(t["categorie"], t["variation"] / 1e3, color=BLUE)
    ax.set_xlabel("Variation du GMV janvier-août 2018 vs 2017 (milliers de BRL)")
    ax.set_title("10 catégories qui contribuent le plus à la croissance")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(nom_figure(out, "fig_q61_croissance_categories.png"), dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------- Q62

def abc_xyz(df, cle, nom, out, x=0.5, y=1.0):
    """df : une ligne par (élément, mois) avec qte et gmv."""
    m = df.pivot_table(index=cle, columns="annee_mois", values="qte", aggfunc="sum", fill_value=0)
    m = m.reindex(columns=MOIS, fill_value=0)
    gmv = df.groupby(cle)["gmv"].sum()
    res = pd.DataFrame({"gmv": gmv, "quantite": m.sum(axis=1), "mois_actifs": (m > 0).sum(axis=1)})
    res["cv_demande"], res["xyz"] = classe_xyz(m.loc[res.index], x, y)
    res = res.sort_values("gmv", ascending=False)
    res["abc"] = classe_abc(res["gmv"])
    res["classe"] = res["abc"] + res["xyz"]
    res["profil"] = np.select(
        [res.classe.isin(["AX", "AY", "BX"]), res.classe.isin(["AZ", "BZ"]), res.classe.eq("CZ")],
        ["stratégique", "à demande irrégulière", "longue traîne irrégulière"], default="standard")
    res = res.reset_index()
    ecrire(res, out, f"q62_abc_xyz_{nom}.csv")
    syn = (res.groupby(["abc", "xyz"]).agg(elements=(cle, "size"), gmv=("gmv", "sum"), quantite=("quantite", "sum"))
           .reset_index())
    syn["part_gmv"] = syn["gmv"] / syn["gmv"].sum()
    syn["part_elements"] = syn["elements"] / syn["elements"].sum()
    ecrire(syn, out, f"q62_abc_xyz_synthese_{nom}.csv")
    noter(f"ABC-XYZ {nom} : éléments et part du GMV par classe",
          "; ".join(f"{r.abc}{r.xyz} {r.elements} ({r.part_gmv * 100:.1f} %)" for r in syn.itertuples()))
    prof = res.groupby("profil").agg(elements=(cle, "size"), gmv=("gmv", "sum"))
    prof["part_gmv"] = prof["gmv"] / prof["gmv"].sum()
    noter(f"Profils {nom}", "; ".join(f"{k} {int(r.elements)} ({r.part_gmv * 100:.1f} %)" for k, r in prof.iterrows()))
    return res, syn


def q62(conn, out):
    print("\nQ62 - Classification ABC-XYZ (fenêtre 2017-01 à 2018-08)")
    base = """
        SELECT {cle} AS element, d.annee_mois, count(*) AS qte, sum(v.price) AS gmv
        FROM dw.fact_ventes v
        JOIN dw.dim_produit p ON p.produit_key = v.produit_key
        JOIN dw.dim_date d ON d.date_key = v.date_achat_key
        WHERE d.annee_mois BETWEEN :d AND :f
        GROUP BY 1, 2"""
    prod = requete(conn, base.format(cle="p.product_id"), d=DEBUT, f=FIN)
    cat = requete(conn, base.format(cle="p.categorie_en"), d=DEBUT, f=FIN)
    rp, sp = abc_xyz(prod, "element", "produits", out)
    rc, sc = abc_xyz(cat, "element", "categories", out)
    rp = rp.rename(columns={"element": "product_id"})
    noter("Produits vendus au moins 3 mois sur 20", int((rp.mois_actifs >= 3).sum()))
    noter("Produits vendus un seul mois", int((rp.mois_actifs == 1).sum()))

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for ax, syn, titre in ((axes[0], sp, "Produits"), (axes[1], sc, "Catégories")):
        g = syn.pivot(index="abc", columns="xyz", values="part_gmv").reindex(index=list("ABC"), columns=list("XYZ")).fillna(0)
        n = syn.pivot(index="abc", columns="xyz", values="elements").reindex(index=list("ABC"), columns=list("XYZ")).fillna(0)
        ax.imshow(g.values, cmap="Blues")
        ax.set_xticks(range(3))
        ax.set_xticklabels(g.columns)
        ax.set_yticks(range(3))
        ax.set_yticklabels(g.index)
        for i in range(3):
            for j in range(3):
                ax.text(j, i, f"{g.values[i, j] * 100:.1f} %\n{int(n.values[i, j])}", ha="center", va="center", fontsize=8,
                        color="white" if g.values[i, j] > g.values.max() / 2 else "black")
        ax.set_title(f"{titre} : part du GMV et nombre")
    fig.tight_layout()
    fig.savefig(nom_figure(out, "fig_q62_abc_xyz.png"), dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------- Q63

def regles(conn, expr, filtre, min_n, total_tous):
    """Support, confiance et lift calculés sur les paniers multi-éléments (au moins 2 éléments distincts).

    Sur tous les paniers, plus de 90 % sont mono-élément : le lift est écrasé (< 1 pour presque toutes les paires)
    et ne mesure plus l'affinité. support_tous_paniers donne la même fréquence rapportée à toutes les commandes.
    """
    paires = requete(conn, f"""
        WITH b0 AS (
            SELECT DISTINCT v.order_id, {expr} AS item
            FROM dw.fact_ventes v JOIN dw.dim_produit p ON p.produit_key = v.produit_key
            WHERE {filtre}),
        b AS (SELECT * FROM b0 WHERE order_id IN (SELECT order_id FROM b0 GROUP BY 1 HAVING count(*) >= 2)),
        c AS (SELECT item, count(*) AS n FROM b GROUP BY 1),
        pr AS (
            SELECT x.item AS a, y.item AS b, count(*) AS n_ab
            FROM b x JOIN b y ON x.order_id = y.order_id AND x.item < y.item
            GROUP BY 1, 2 HAVING count(*) >= :min_n)
        SELECT pr.a, pr.b, pr.n_ab, ca.n AS n_a, cb.n AS n_b,
               (SELECT count(DISTINCT order_id) FROM b) AS total_multi
        FROM pr JOIN c ca ON ca.item = pr.a JOIN c cb ON cb.item = pr.b""", min_n=min_n)
    if paires.empty:
        return paires
    total = int(paires["total_multi"].iloc[0])
    paires = paires.drop(columns="total_multi")
    sens1 = paires.rename(columns={"a": "antecedent", "b": "consequent", "n_a": "n_antecedent", "n_b": "n_consequent"})
    sens2 = paires.rename(columns={"b": "antecedent", "a": "consequent", "n_b": "n_antecedent", "n_a": "n_consequent"})
    r = pd.concat([sens1, sens2], ignore_index=True)
    r["paniers_multi"] = total
    r["support"] = r["n_ab"] / total
    r["support_tous_paniers"] = r["n_ab"] / total_tous
    r["confiance"] = r["n_ab"] / r["n_antecedent"]
    r["lift"] = r["n_ab"] * total / (r["n_antecedent"] * r["n_consequent"])
    return r.sort_values(["lift", "n_ab"], ascending=False).reset_index(drop=True)


def q63(conn, out, min_cat, min_prod):
    print("\nQ63 - Règles d'association (paniers multi-éléments : au moins 2 catégories ou 2 produits distincts)")
    stats = requete(conn, """
        SELECT count(*) AS commandes,
               count(*) FILTER (WHERE nb_articles >= 2) AS plusieurs_articles,
               count(*) FILTER (WHERE nb_produits >= 2) AS plusieurs_produits,
               count(*) FILTER (WHERE nb_categories >= 2) AS plusieurs_categories
        FROM (SELECT v.order_id, count(*) AS nb_articles, count(DISTINCT v.produit_key) AS nb_produits,
                     count(DISTINCT p.categorie_en) AS nb_categories
              FROM dw.fact_ventes v JOIN dw.dim_produit p ON p.produit_key = v.produit_key
              GROUP BY 1) t""").iloc[0]
    total = int(stats["commandes"])
    for k in ("plusieurs_articles", "plusieurs_produits", "plusieurs_categories"):
        noter(f"Commandes avec {k.replace('plusieurs_', '>= 2 ')} (sur {total})",
              f"{int(stats[k])} ({stats[k] / total * 100:.2f} %)")

    rc = regles(conn, "p.categorie_en", "p.categorie_en <> 'not_specified'", min_cat, total)
    rp = regles(conn, "p.product_id", "true", min_prod, total)
    noter(f"Règles catégories (paires avec au moins {min_cat} commandes, deux sens)", len(rc))
    noter(f"Règles produits (paires avec au moins {min_prod} commandes, deux sens)", len(rp))
    ecrire(rc, out, "q63_regles_categories.csv")
    ecrire(rp, out, "q63_regles_produits.csv")

    # Q64 : candidats de vente croisée = lift > 1 et assez de commandes ; classés par confiance
    if len(rc):
        cand = rc[(rc.lift > 1.5) & (rc.confiance >= 0.05)].sort_values("confiance", ascending=False)
        ecrire(cand, out, "q64_candidats_vente_croisee_categories.csv")
        noter("Q64 : règles de catégories avec lift > 1,5 et confiance >= 5 % (paniers multi-catégories)", len(cand))
        top = rc.sort_values("n_ab", ascending=False).head(5)
        noter("Q63 : 5 paires de catégories les plus fréquentes",
              "; ".join(f"{r.antecedent} + {r.consequent} ({r.n_ab} commandes, lift {r.lift:.1f})" for r in top.itertuples()))

        s = rc.sort_values("n_ab", ascending=False).drop_duplicates(subset="n_ab").head(40)
        fig, ax = plt.subplots(figsize=(7.5, 4.5))
        pt = ax.scatter(s["support"] * 100, s["confiance"] * 100, c=s["lift"], s=np.clip(s["lift"] * 12, 12, 200),
                        cmap="viridis")
        fig.colorbar(pt, label="Lift")
        ax.set_xlabel("Support (% des paniers multi-catégories)")
        ax.set_ylabel("Confiance (%)")
        ax.set_title("Règles d'association entre catégories")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(nom_figure(out, "fig_q63_regles_categories.png"), dpi=200)
        plt.close(fig)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("OLIST_DB"), help="URL PostgreSQL (ou variable OLIST_DB)")
    ap.add_argument("--out", default=str(ETL_DIR.parent / "resultats" / "partie7"), help="dossier des résultats")
    ap.add_argument("--min-paires-categories", type=int, default=10, help="commandes minimum pour une paire de catégories")
    ap.add_argument("--min-paires-produits", type=int, default=5, help="commandes minimum pour une paire de produits")
    a = ap.parse_args()
    if not a.db:
        sys.exit("Indiquez --db ou la variable d'environnement OLIST_DB")

    out = Path(a.out)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    url = a.db.replace("+psycopg2", "")
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg2://", 1))   # psycopg2, pas psycopg 3
    with engine.connect() as conn:
        if requete(conn, "SELECT to_regclass('dw.fact_ventes') IS NOT NULL AS ok").iloc[0, 0] is False:
            sys.exit("Le schéma dw est vide : lancez d'abord python etl/charger_dw.py")
        q60(conn, out)
        q61(conn, out)
        q62(conn, out)
        q63(conn, out, a.min_paires_categories, a.min_paires_produits)

    ecrire(pd.DataFrame(RESUME), out, "resume_partie7.csv")
    print(f"\nTerminé -> {out}")


if __name__ == "__main__":
    main()