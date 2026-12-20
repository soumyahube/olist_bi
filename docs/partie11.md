# Partie 11 : simulation et analyse prédictive (Q83 à Q86)

Script : `etl/analyse_partie11.py`. Source : schéma `dw` (`fact_ventes`, `dim_date`). Résultats : `resultats/partie11/`.

## Méthode

| Choix | Valeur |
|---|---|
| GMV | somme de `price` hors transport, tous statuts (indicateur 35) |
| Fenêtre | 2017-01 à 2018-08 (20 mois complets, voir `dim_date.md`) |
| Entraînement / test | 14 premiers mois (2017-01 à 2018-02) / 6 derniers mois (2018-03 à 2018-08) |
| Modèle | tendance log-linéaire (droite sur log(GMV)), même formule que Q60 |
| Référence | naïve : le mois prochain = le dernier mois observé |
| Mesures d'erreur | MAE, RMSE (en BRL), MAPE (en %), biais moyen |

## Q83 : série mensuelle du GMV

La série reprend les **20 mois** de Q60 (`q83_serie_mensuelle_gmv.csv`) : de **120 313 BRL** en janvier 2017 à **854 686 BRL** en août 2018, pour un total de **13 541 712,78 BRL**. 2016 est exclu (quasi vide), ainsi que septembre et octobre 2018 (incomplets) : les inclure ferait croire à un effondrement qui n'existe pas.

Figure : `figures/fig_q83_serie_gmv.png`.

## Q84 : prévision contre référence naïve

**Principe.** On cache les 6 derniers mois, on les prévoit avec les 14 précédents, puis on compare au GMV réel. Le modèle ne voit jamais l'avenir qu'il doit prédire. Deux évaluations : **horizon complet** (une seule prévision de 6 mois, cas le plus dur et le plus proche de Q85) et **glissante** (un mois à la fois, modèle ré-entraîné avec les mois déjà connus).

| Évaluation | Modèle | MAE | RMSE | MAPE | Biais |
|---|---|---|---|---|---|
| Horizon complet | Naïf | 87 771 | 107 213 | 9,0 % | -87 771 |
| Horizon complet | Log-linéaire | 827 041 | 928 815 | 91,9 % | +827 041 |
| Glissante | Naïf | 59 199 | 80 999 | 6,5 % | -1 751 |
| Glissante | Log-linéaire | 449 670 | 464 208 | 49,2 % | +449 670 |

**Lecture.** MAE : erreur moyenne en BRL. RMSE : idem, mais les gros écarts pèsent plus. Biais positif : surestimation moyenne ; négatif : sous-estimation.

**Conclusion : le modèle log-linéaire ne bat pas la référence naïve.** Sur l'horizon complet, son RMSE est **8,7 fois plus élevé** (928 815 contre 107 213, soit -766 % de réduction d'erreur) ; en glissante, 5,7 fois plus élevé. Le naïf gagne dans les deux évaluations.

La cause est la pente : la tendance estimée sur l'entraînement est de **13,1 % de croissance par mois**, tirée par la montée en charge de 2017. Prolongée sur 6 mois, elle double presque le GMV prévu (MAPE de 91,9 %), alors que la croissance réelle a ralenti. Le biais du naïf est négatif et égal à sa MAE : chaque mois de test est au-dessus du niveau de février 2018, le GMV a donc continué à progresser, mais bien plus doucement que la droite exponentielle.

Figure : `figures/fig_q84_prevision_test.png`.

## Q85 : trois scénarios What-if

GMV = nombre de commandes × panier moyen, sur les 6 mois après août 2018 (septembre 2018 à février 2019).

- **Base** : le modèle gagnant de Q84 (horizon complet), donc le **naïf**, appliqué au nombre de commandes : le central est un plateau au niveau d'août 2018. Panier moyen de base : moyenne des 6 derniers mois, soit **140,27 BRL**.
- Les deux effets se **multiplient** : le pessimiste vaut 0,90 × 0,95 - 1 = **-14,5 %** du central, pas -15 %. Le script vérifie ce point (-14,5 contre -14,5). De même l'optimiste vaut +15,5 %.

| Scénario | Commandes | Panier moyen | GMV sur 6 mois (BRL) | Écart au central |
|---|---|---|---|---|
| Pessimiste | -10 % | -5 % | 4 642 646 | -14,5 % |
| Central | 0 % | 0 % | 5 429 995 | 0 % |
| Optimiste | +10 % | +5 % | 6 271 644 | +15,5 % |

Figure : `figures/fig_q85_scenarios.png`. Les mêmes paramètres existent côté Power BI (paramètre What-if de la Partie 5).

## Q86 : interprétation, hypothèses, limites

**Interprétation.** Un modèle n'est utile que s'il bat la référence naïve ; ici la tendance log-linéaire échoue nettement, car elle extrapole une croissance de **13,1 % par mois** qui ne dure pas. Le scénario central, bâti sur le naïf, est donc prudent : un plateau, sans croissance. L'écart de -14,5 % à +15,5 % mesure la **sensibilité** du GMV aux commandes et au panier, pas une probabilité.

**Hypothèses**
- Le nombre de commandes reste proche de son niveau d'août 2018 (modèle naïf).
- Le panier moyen reste proche de sa moyenne récente (140,27 BRL, stable en 2017 et 2018).
- Les variations de ±10 % (commandes) et ±5 % (panier) sont des hypothèses de travail, pas des prévisions.

**Limites**
- **Historique court** : 20 mois, dont 14 pour entraîner. Une droite estimée sur si peu de points est fragile.
- **Croissance non stationnaire** : la pente de 13,1 % par mois ne peut pas durer. Le biais de +827 041 BRL par mois du log-linéaire montre la surestimation qui en découle.
- **Pas de saisonnalité annuelle estimable** : chaque mois de septembre à décembre n'est observé qu'une fois. Le pic de novembre 2017 (Black Friday) est invisible pour le modèle ; le scénario central, un plateau, **ne contient donc pas** le pic de novembre 2018 et sous-estime probablement cette période.
- **Test sur 6 points seulement** : MAE et RMSE sont instables, un seul mois atypique peut changer le classement.
- **Pas de variables explicatives** (marketing, prix, concurrence) ni d'intervalle de confiance.
- Les scénarios sont des **simulations de sensibilité**, pas des probabilités.

## Validation

| Contrôle | Attendu | Obtenu |
|---|---|---|
| Série Q83 = série Q60 (20 mois, mêmes GMV) | identique à `q60_gmv_mensuel.csv` | à vérifier |
| Somme du GMV de la série | 13 591 643,70 (GMV total) moins les mois hors fenêtre (2016, 2018-09) | 13 541 712,78 (écart de 49 930,92) |
| Nombre de mois | 20 | 20 |
| Scénario central = projection du modèle gagnant | écart au central = 0 % | 0,0 % |
| Effet combiné du pessimiste | -14,5 % | -14,5 % |