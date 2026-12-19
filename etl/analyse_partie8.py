"""Olist BI - Partie 8 : tests statistiques et figures (Q65 à Q70).

Prérequis : avoir exécuté validation_partie8.sql (tables du schéma p8).
Usage : python analyse_partie8.py --db postgresql+psycopg2://postgres:MOT_DE_PASSE@localhost:5432/olist_dw --out ./figures_p8
"""
import argparse, json, os
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from scipy import stats
import statsmodels.api as sm
from sqlalchemy import create_engine

ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True)
ap.add_argument("--out", default="figures_p8")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
eng = create_engine(a.db)
q = lambda s: pd.read_sql(s, eng)

BLUE, ORANGE, INK, GREY = "#257de0", "#f47230", "#191919", "#666666"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": "#cccccc",
                     "axes.spines.top": False, "axes.spines.right": False, "axes.labelcolor": GREY,
                     "xtick.color": GREY, "ytick.color": GREY, "axes.titlecolor": INK})
res = {}

def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h

# ------------------------------------------------------------- Q66/Q67
rfm = q("select * from p8.rfm")
seg = q("""select g.segment, count(distinct g.client) p, sum(v.gmv) gmv
           from p8.rfm g join p8.commandes_valides v on v.client=g.client group by 1 order by 1""")
seg["pct_p"] = 100 * seg.p / seg.p.sum()
seg["pct_gmv"] = 100 * seg.gmv / seg.gmv.sum()
fig, ax = plt.subplots(figsize=(7.2, 3.6))
y = np.arange(len(seg))[::-1]
lab = seg.segment.str[2:]
ax.barh(y + 0.19, seg.pct_p, 0.36, color=BLUE, label="Part des clients")
ax.barh(y - 0.19, seg.pct_gmv, 0.36, color=ORANGE, label="Part du GMV")
for yy, v in zip(y + 0.19, seg.pct_p): ax.text(v + 0.4, yy, f"{v:.1f} %", va="center", color=GREY, fontsize=8)
for yy, v in zip(y - 0.19, seg.pct_gmv): ax.text(v + 0.4, yy, f"{v:.1f} %", va="center", color=GREY, fontsize=8)
ax.set_yticks(y); ax.set_yticklabels(lab, color=INK); ax.set_xlabel("% du total")
ax.legend(frameon=False, loc="lower right"); ax.set_xlim(0, 50)
ax.set_title("Poids des segments RFM : clients et GMV", loc="left", fontsize=10)
fig.tight_layout(); fig.savefig(f"{a.out}/fig1_segments.png", dpi=200); plt.close(fig)

# ------------------------------------------------------------- Q68/Q69
m = q("""select to_char(cohorte,'YYYY-MM') c, taille, rang, clients, retention_pct from p8.cohorte_matrice
         where cohorte >= date '2017-01-01'
         and extract(year from cohorte)*12+extract(month from cohorte)+rang <= 2018*12+8""")
piv = m.pivot(index="c", columns="rang", values="retention_pct")
sizes = m.drop_duplicates("c").set_index("c").taille
piv = piv.drop(columns=0).reindex(columns=range(1, 20)).drop(index="2018-08")
obs = np.full(piv.shape, np.nan)
for i, c in enumerate(piv.index):
    idx = int(c[:4]) * 12 + int(c[5:])
    for j, k in enumerate(piv.columns):
        if idx + k <= 2018 * 12 + 8: obs[i, j] = 0 if np.isnan(piv.values[i, j]) else piv.values[i, j]
cm = LinearSegmentedColormap.from_list("b", ["#cce3fd", "#257de0", "#0e3d7e"])
fig, ax = plt.subplots(figsize=(7.6, 5.0))
ax.imshow(np.ma.masked_invalid(obs), cmap=cm, vmin=0, vmax=1.0, aspect="auto")
ax.set_xticks(range(len(piv.columns))); ax.set_xticklabels(piv.columns, fontsize=7)
ax.set_yticks(range(len(piv.index))); ax.set_yticklabels([f"{c} (n={sizes[c]:,})".replace(",", " ") for c in piv.index], fontsize=7)
for i in range(obs.shape[0]):
    for j in range(obs.shape[1]):
        v = obs[i, j]
        if not np.isnan(v): ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=5.5,
                                    color="white" if v > 0.55 else INK)
ax.set_xlabel("Mois depuis le premier achat (rang k)"); ax.set_ylabel("Cohorte")
ax.set_title("Rétention par cohorte (% de la cohorte qui commande au rang k) ; cases vides = non observables",
             loc="left", fontsize=8.5)
for s_ in ax.spines.values(): s_.set_visible(False)
fig.tight_layout(); fig.savefig(f"{a.out}/fig2_cohortes.png", dpi=200); plt.close(fig)

curve = q("""
with t as (select cohorte, taille from p8.cohorte_matrice where rang=0 and cohorte>=date '2017-01-01'),
g as (select t.cohorte,t.taille,k.rang from t cross join generate_series(1,12) k(rang)
      where extract(year from t.cohorte)*12+extract(month from t.cohorte)+k.rang <= 2018*12+8)
select g.rang, count(*) cohortes, sum(g.taille) base, coalesce(sum(m.clients),0) actifs
from g left join p8.cohorte_matrice m on m.cohorte=g.cohorte and m.rang=g.rang group by 1 order by 1""")
curve["p"] = 100 * curve.actifs / curve.base
ci = np.array([wilson(k, n) for k, n in zip(curve.actifs, curve.base)]) * 100
fig, ax = plt.subplots(figsize=(6.4, 3.2))
ax.fill_between(curve.rang, ci[:, 0], ci[:, 1], color=BLUE, alpha=0.18, lw=0)
ax.plot(curve.rang, curve.p, color=BLUE, lw=2, marker="o", ms=4)
for r_, p_, c_ in zip(curve.rang, curve.p, curve.cohortes):
    if r_ in (1, 3, 6, 9, 12): ax.annotate(f"{p_:.2f} %\n({c_} cohortes)", (r_, p_), textcoords="offset points",
                                           xytext=(0, 9), ha="center", fontsize=7, color=GREY)
ax.set_ylim(0, 0.85); ax.set_xticks(range(1, 13))
ax.set_xlabel("Mois depuis le premier achat (rang k)"); ax.set_ylabel("% des clients actifs")
ax.set_title("Rétention moyenne pondérée, cohortes observables seulement (IC 95 %)", loc="left", fontsize=9)
fig.tight_layout(); fig.savefig(f"{a.out}/fig3_courbe_retention.png", dpi=200); plt.close(fig)

c3 = q("""
with t as (select cohorte, taille from p8.cohorte_matrice where rang=0 and cohorte>=date '2017-01-01'),
c as (select cohorte, count(distinct client) r from p8.cohorte_activite where rang between 1 and 3 group by 1)
select to_char(t.cohorte,'YYYY-MM') c, t.taille n, coalesce(c.r,0) r from t left join c using(cohorte)
where extract(year from t.cohorte)*12+extract(month from t.cohorte)+3 <= 2018*12+8 order by t.cohorte""")
tab = np.array([c3.r, c3.n - c3.r])
chi, pv, dof, _ = stats.chi2_contingency(tab)
res["q69_hetero_3m"] = dict(chi2=chi, dof=int(dof), p=pv, pooled=100 * c3.r.sum() / c3.n.sum(),
                            n=int(c3.n.sum()), r=int(c3.r.sum()))
# comparaison par périodes (début 2017, fin 2017, début 2018)
grp = np.where(c3.c < "2017-07", "2017 S1", np.where(c3.c < "2018-01", "2017 S2", "2018 (jan.-mai)"))
gg = c3.assign(g=grp).groupby("g")[["r", "n"]].sum()
gg["pct"] = 100 * gg.r / gg.n
res["q69_periodes_3m"] = gg.round(3).reset_index().to_dict("records")
chi2g, pg, _, _ = stats.chi2_contingency(np.array([gg.r, gg.n - gg.r]))
res["q69_periodes_p"] = pg
# fig 4 : taux cumulé à 3 mois par cohorte
lo_hi = np.array([wilson(r_, n_) for r_, n_ in zip(c3.r, c3.n)]) * 100
p3 = 100 * c3.r / c3.n
fig, ax = plt.subplots(figsize=(7.2, 3.2))
x = np.arange(len(c3))
ax.vlines(x, lo_hi[:, 0], lo_hi[:, 1], color="#9dc8f7", lw=2)
ax.plot(x, p3, "o", color=BLUE, ms=5)
ax.axhline(res["q69_hetero_3m"]["pooled"], color=ORANGE, lw=1.5, ls="--")
ax.text(len(c3) - 0.5, res["q69_hetero_3m"]["pooled"] + 0.06, f"moyenne {res['q69_hetero_3m']['pooled']:.2f} %",
        color=GREY, ha="right", fontsize=8)
ax.set_xticks(x); ax.set_xticklabels(c3.c, rotation=60, fontsize=7); ax.set_ylim(0, 2.2)
ax.set_ylabel("% rachat cumulé à 3 mois")
ax.set_title("Rachat cumulé à 3 mois par cohorte (IC 95 %)", loc="left", fontsize=9)
fig.tight_layout(); fig.savefig(f"{a.out}/fig4_rachat_3m.png", dpi=200); plt.close(fig)

# ------------------------------------------------------------- Q70
d = q("select * from p8.q70_eligible")
d["y"] = d.rachat_180j_apres_avis.astype(int)
d["grp"] = np.where(d.review_score <= 2, "négatif", np.where(d.review_score == 3, "neutre", "positif"))
by = d.groupby("review_score").y.agg(["sum", "count"])
by["pct"] = 100 * by["sum"] / by["count"]
by[["lo", "hi"]] = [[x * 100 for x in wilson(k, n)] for k, n in zip(by["sum"], by["count"])]
res["q70_par_note"] = by.round(3).reset_index().to_dict("records")
tab5 = np.array([by["sum"], by["count"] - by["sum"]])
chi, pv, dof, _ = stats.chi2_contingency(tab5)
n = tab5.sum()
res["q70_chi2_notes"] = dict(chi2=chi, dof=int(dof), p=pv, cramer_v=float(np.sqrt(chi / n)))
rho, prho = stats.spearmanr(d.review_score, d.y)
res["q70_spearman"] = dict(rho=rho, p=prho)
g3 = d.groupby("grp").y.agg(["sum", "count"])
g3["pct"] = 100 * g3["sum"] / g3["count"]
res["q70_par_groupe"] = g3.round(3).reset_index().to_dict("records")
neg, pos = g3.loc["négatif"], g3.loc["positif"]
a_, b_, c_, d_ = neg["sum"], neg["count"] - neg["sum"], pos["sum"], pos["count"] - pos["sum"]
orr = (a_ * d_) / (b_ * c_)
se = np.sqrt(1 / a_ + 1 / b_ + 1 / c_ + 1 / d_)
res["q70_or_neg_vs_pos"] = dict(OR=orr, lo=np.exp(np.log(orr) - 1.96 * se), hi=np.exp(np.log(orr) + 1.96 * se),
                                p_fisher=stats.fisher_exact([[a_, b_], [c_, d_]])[1])
res["q70_taux_global"] = 100 * d.y.mean()
# régression logistique ajustée (livraison sans date exclue : retard indéterminé)
d_all = d
d = d.dropna(subset=["livree_en_retard"])
res["q70_logit_n"] = int(len(d))
X = pd.DataFrame({"negatif": (d.review_score <= 2).astype(int), "neutre": (d.review_score == 3).astype(int),
                  "log_montant_1ere": np.log(d.gmv_1ere.astype(float)),
                  "retard": d.livree_en_retard.astype(int)})
ts_ = pd.to_datetime(d.ts_achat)
trim = ts_.dt.year.astype(str) + "S" + ((ts_.dt.month > 6) + 1).astype(str)
trim = trim.where(ts_ >= "2017-01-01", "2016")
X = pd.concat([X, pd.get_dummies(trim, prefix="T", drop_first=True).astype(int)], axis=1)
mod = sm.Logit(d.y, sm.add_constant(X.astype(float))).fit(disp=0)
ci_ = mod.conf_int()
res["q70_logit"] = {k: dict(OR=float(np.exp(mod.params[k])), lo=float(np.exp(ci_.loc[k, 0])),
                            hi=float(np.exp(ci_.loc[k, 1])), p=float(mod.pvalues[k]))
                    for k in ["negatif", "neutre", "log_montant_1ere", "retard"]}
d = d_all
# sensibilité : définitions du réachat
sens = {}
for col in ["rachat_180j_apres_avis", "rachat_180j_apres_achat", "rachat_sans_limite"]:
    t = d.groupby("grp")[col].agg(["sum", "count"])
    sens[col] = {k: round(100 * v["sum"] / v["count"], 3) for k, v in t.iterrows()}
    ch = stats.chi2_contingency(np.array([t["sum"], t["count"] - t["sum"]]))
    sens[col]["p_chi2"] = float(ch[1])
res["q70_sensibilite"] = sens
# couverture
res["q70_population"] = dict(eligibles=int(len(d)), avec_avis=int(q("select count(*) c from p8.q70_base").c[0]))

fig, ax = plt.subplots(figsize=(6.0, 3.2))
ax.vlines(by.index, by.lo, by.hi, color="#9dc8f7", lw=3)
ax.plot(by.index, by.pct, "o", color=BLUE, ms=6)
ax.axhline(res["q70_taux_global"], color=ORANGE, lw=1.5, ls="--")
for k, r_ in by.iterrows(): ax.text(k, r_.hi + 0.1, f"{r_.pct:.2f} %\n(n={int(r_['count']):,})".replace(",", " "),
                                    ha="center", fontsize=7, color=GREY)
ax.set_xlabel("Note de la première commande"); ax.set_ylabel("% de réachat sous 180 jours")
ax.set_ylim(0, 3.2); ax.set_xticks([1, 2, 3, 4, 5])
ax.set_title("Réachat selon la note initiale (IC 95 %)", loc="left", fontsize=9)
fig.tight_layout(); fig.savefig(f"{a.out}/fig5_satisfaction_rachat.png", dpi=200); plt.close(fig)

with open(f"{a.out}/resultats_stats.json", "w", encoding="utf-8") as fh:
    json.dump(res, fh, ensure_ascii=False, indent=1, default=float)
print(json.dumps(res, ensure_ascii=False, indent=1, default=float))
