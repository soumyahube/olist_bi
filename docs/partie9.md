# Partie 9 : Logistics Intelligence et expérience client (Q71 à Q76)

Script : `etl/analyse_partie9.py`. Source : schéma `dw` (`fact_commandes`, `fact_ventes`, `fact_evaluations`, `dim_geographie`, `dim_produit`) et `clean_final.orders` pour les dates d'étapes. Résultats : `resultats/partie9/`. Lecture seule sur la base.

## Méthode

| Choix | Valeur |
|---|---|
| Périmètre | commandes `delivered` avec date de livraison client : **96 470** |
| Délais d'étape | mêmes règles que `dw_ajout_delais_q50.sql` : NULL si la chronologie de l'étape est incohérente |
| Retard | date de livraison moins date estimée, en jours calendaires (indicateur 52) ; à temps si l'écart est ≤ 0 |
| Distance | haversine entre les préfixes postaux du vendeur et du client (coordonnées médianes de `dim_geographie`) |
| Périmètre de la distance | commandes à un seul vendeur, préfixes connus : 94 724 sur 96 470 (98,2 %) |
| Satisfaction | dernière évaluation de chaque commande (`is_latest_review_of_order = 1`) |
| Catégories | une commande à plusieurs catégories compte dans chacune (comme en Partie 7) |
| SLA simulés | approbation ≤ 2 j, préparation ≤ 5 j, transport ≤ 15 j (voir Q76) |

## Q71 : décomposition du cycle de commande

| Étape | Moyenne (j) | Médiane (j) | P90 (j) | Part du cycle |
|---|---|---|---|---|
| Approbation | 0,43 | 0,01 | 1,44 | 3,4 % |
| Préparation (vendeur) | 2,85 | 1,85 | 6,02 | 22,6 % |
| Transport | 9,33 | 7,10 | 18,90 | **74,0 %** |

- Le **transport** concentre près des trois quarts du cycle. La **préparation par le vendeur** est le second poste (22,6 %).
- L'approbation est quasi immédiate pour la majorité des commandes (médiane 0,01 j), mais quelques cas lents tirent la moyenne à 0,43 j (P90 à 1,44 j).
- Pour chaque étape, la moyenne est nettement au-dessus de la médiane : les distributions sont asymétriques, avec une queue de commandes très lentes.

*[Capture à insérer : `fig_q71_cycle.png` et `fig_q71_cycle_par_etat.png`.]*

## Q72 : délais réels et estimés par État et par catégorie

- Le délai estimé dépasse le délai réel de **11,2 jours en moyenne**. La date promise est donc très prudente, ce qui explique que seules **6,8 %** des livraisons soient en retard.
- État au plus faible taux de livraison à temps : **AL, 78,5 %** (contre 93,2 % pour l'ensemble, soit 1 moins 6,8 %).
- Catégories (au moins 100 commandes) les moins ponctuelles : `audio` (88,2 %), `home_confort` (90,6 %), `fashion_underwear_beach` (90,6 %).

Détail complet dans `q72_reel_vs_estime_par_etat.csv` et `q72_reel_vs_estime_par_categorie.csv`.

*[Capture à insérer : `fig_q72_reel_vs_estime_etat.png` et `fig_q72_categories.png`.]*

## Q73 : distance vendeur-client

| Distance avec... | Pearson | Spearman |
|---|---|---|
| Délai total | 0,39 | 0,54 |
| Délai de transport | 0,42 | 0,62 |
| Frais de transport | 0,32 | 0,59 |
| Frais / prix des produits | 0,20 | 0,22 |

- Plus le vendeur est loin du client, plus le transport est long et coûteux : association **modérée à forte** en rang (Spearman 0,54 à 0,62).
- Spearman est supérieur à Pearson : la relation est croissante mais **pas linéaire**, et les valeurs extrêmes pèsent sur Pearson.
- Le lien avec le ratio frais / prix est faible (0,2) : la distance coûte en valeur absolue, mais le poids des produits et leur prix interviennent aussi.

*[Capture à insérer : `fig_q73_distance.png`.]*

## Q74 : poids, frais de transport et satisfaction (95 307 commandes)

| Variables | Pearson | Spearman |
|---|---|---|
| Poids / frais de transport | 0,64 | 0,49 |
| Poids / note | -0,06 | -0,03 |
| Frais de transport / note | -0,09 | -0,09 |
| Frais / prix / note | -0,02 | -0,03 |

- Le poids explique en bonne partie les frais de transport (0,64).
- La satisfaction est **presque indépendante** du poids et du coût de transport (|corrélation| inférieure à 0,1). Le client note la livraison, pas le prix du transport (voir Q75).

*[Capture à insérer : `fig_q74_poids_transport_satisfaction.png`.]*

## Q75 : évaluations des commandes à temps et en retard

| Situation | Commandes évaluées | Score moyen | Évaluations négatives |
|---|---|---|---|
| À temps | 88 984 | **4,29** | 9,2 % |
| En retard | 6 345 | **2,27** | 62,4 % |

Score moyen selon le retard : à temps **4,29**, 1 à 3 jours **3,29**, 4 à 7 jours **2,11**, 8 à 14 jours **1,67**, plus de 14 jours **1,72**.

- C'est le résultat le plus net de la partie : un retard fait chuter la note de plus de 2 points, et plus de 6 évaluations sur 10 sont négatives.
- La baisse est rapide dès les premiers jours (-1 point pour 1 à 3 jours) puis se stabilise vers 1,7 : au-delà d'une semaine, le client est déjà insatisfait.
- Association, pas causalité : une commande en retard cumule souvent d'autres problèmes (produit perdu, mauvais suivi).

*[Capture à insérer : `fig_q75_satisfaction_retard.png`.]*

## Q76 : SLA simulés, violations et actions correctives

**Choix des seuils.** Un premier essai à 1 / 3 / 10 jours donnait 17,5 %, 31,9 % et 32,7 % de violations par étape, et 41,6 % des vendeurs en dépassement : irréaliste. Les seuils retenus sont proches du **P90 observé** en Q71 (1,44 / 6,02 / 18,90 j) : **2 j** pour l'approbation, **5 j** pour la préparation, **15 j** pour le transport.

| SLA | Seuil | Taux de violation |
|---|---|---|
| Approbation | 2 j | 5,2 % |
| Préparation (vendeur) | 5 j | 14,7 % |
| Transport | 15 j | 15,6 % |
| Promesse client (date estimée) | date estimée | 6,8 % |
| Au moins une étape | - | 31,4 % |

- **Vendeurs** (615 avec au moins 30 commandes à vendeur unique) : **16,3 %**, soit une centaine, dépassent 30 % de violations du SLA de préparation.
- Score moyen **sans** violation d'étape : **4,35** ; **avec** : **3,73**.
- Les SLA d'étape (31,4 %) sont plus stricts que la promesse faite au client (6,8 %), car la date estimée contient une marge d'environ 11 jours. Un retard d'étape ne devient visible pour le client que s'il consomme cette marge.

| Priorité | Action corrective | Appui dans les données | Impact | Faisabilité |
|---|---|---|---|---|
| 1 | Suivre et accompagner les vendeurs hors SLA de préparation (tableau de bord, alerte, pénalité ou formation) | une centaine de vendeurs au-dessus de 30 % de violations ; préparation = 22,6 % du cycle | fort | forte |
| 2 | Alerter et informer le client dès qu'un retard est prévisible (communication proactive) | la note passe de 4,29 à 3,29 dès 1 à 3 jours de retard | fort | forte |
| 3 | Revoir la date promise par État : plus réaliste pour les États lents, plus courte pour les rapides | marge moyenne de 11,2 j ; AL à 78,5 % à temps | moyen | moyenne |
| 4 | Réduire le temps de transport : transporteurs régionaux, vendeurs proches des zones de forte demande | transport = 74 % du cycle ; lien avec la distance (Spearman 0,62) | fort | moyenne |
| 5 | Examiner les catégories les moins ponctuelles (`audio`, `home_confort`, `fashion_underwear_beach`) | taux à temps de 88 à 91 % | moyen | forte |
| 6 | Examiner les approbations lentes (hypothèse à vérifier : lien avec le moyen de paiement) | P90 à 1,44 j contre médiane 0,01 j | faible | moyenne |

Chaque action devrait être testée avant déploiement (par exemple sur un État ou un groupe de vendeurs pilote).

*[Capture à insérer : `fig_q76_violations_etat.png`.]*

## Limites

- **Distance approximative** : elle est calculée entre des préfixes postaux (coordonnées médianes), pas entre adresses. Les commandes multi-vendeurs et les préfixes inconnus sont exclus (1 746 commandes au total, 1,8 %).
- **Corrélations** : elles mesurent des associations, pas des causes. La région, la catégorie et la période peuvent expliquer une partie des liens (par exemple distance et délai).
- **Périmètre livré** : les commandes annulées ou jamais livrées sont absentes, alors qu'elles sont probablement les plus mal notées.
- **Évaluations** : seules les commandes évaluées entrent dans Q74, Q75 et le lien SLA / score.
- **SLA simulés** : les seuils sont des hypothèses calibrées sur les percentiles observés. Dans une vraie entreprise, ils viendraient d'objectifs contractuels.

## Validation

| Contrôle | Résultat |
|---|---|
| Commandes livrées analysées | 96 470 = valeur de l'indicateur 52 |
| Taux de violation de la promesse | 6,8 % = taux de retard de l'indicateur 52 (0,0677) |
| Somme des parts du cycle | 3,4 + 22,6 + 74,0 = 100 % |
| Somme des délais moyens d'étape | 0,43 + 2,85 + 9,33 = 12,61 j. À comparer au délai total moyen de l'indicateur 51 (à vérifier : un petit écart est normal, chaque étape exclut ses chronologies incohérentes) |
| Commandes évaluées : à temps + en retard | 88 984 + 6 345 = 95 329 sur 96 470 |
| Commandes avec distance | 94 724 sur 96 470 (98,2 %) |
| Contrôle SQL indépendant | à exécuter : `sql/03_dw/validation_partie7_9.sql`, valeurs attendues en commentaire |

## Exécution

```
python etl/analyse_partie9.py --sla-approbation 2 --sla-preparation 5 --sla-transport 15
```
