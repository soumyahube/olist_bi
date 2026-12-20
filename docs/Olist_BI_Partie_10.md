# Olist BI : Seller Intelligence et Payment Intelligence

**Projet n° 2 : Business Intelligence avancée**
Partie 10 : questions 77 à 82
Réalisé par le binôme : EL Mettichi Ilhame, Laaouina Soumya
Encadré par Pr. Amar AMAKSSOUM, année universitaire 2026-2027

## Introduction

Cette partie analyse les vendeurs et les paiements de la marketplace Olist sur le Data Warehouse (schéma `dw`). Elle mesure la concentration du GMV, construit un score multicritère des vendeurs, teste la robustesse de son classement, décrit les moyens de paiement et rapproche les paiements des montants des articles. Tous les chiffres viennent du script `analyse_partie10.py` (fichiers dans `resultats/partie10/`).

**Choix méthodologiques**

| Élément | Choix | Raison |
| --- | --- | --- |
| GMV | Somme de `price` hors transport, commandes ni `canceled` ni `unavailable` | Même périmètre qu'aux Parties 5 et 6 |
| Périmètre logistique et satisfaction | Commandes `delivered` à un seul vendeur | Une commande multi-vendeurs n'a pas de délai ni de note attribuable à un vendeur (règle de la Partie 9) |
| Évaluation retenue | La dernière de chaque commande | Évite de compter deux fois une commande évaluée plusieurs fois |
| Retard | Date de livraison − date estimée, en jours calendaires ; à temps si écart ≤ 0 | Même définition que l'indicateur 52 |
| Seuil de classement | Au moins 30 commandes livrées par vendeur | Évite les notes instables sur de petits effectifs |
| Rapprochement | Articles et paiements agrégés au grain commande avant toute jointure | Évite la double comptabilisation (+28,55 % sur les paiements avec une jointure directe, Partie 2) |
| Tolérance d'égalité | 0,01 BRL | Arrondis des montants |

Volumes analysés : 112 101 lignes de ventes (hors statuts exclus), 96 470 commandes livrées avec date de livraison, 102 567 séquences de paiement.

## Q77. Concentration du GMV et vendeurs stratégiques

| Mesure | Valeur |
| --- | --- |
| Vendeurs actifs (GMV > 0) | 3 053 |
| GMV total | 13 494 400,74 BRL |
| Part du top 10 (indicateur 57) | 13,2 % |
| Part du top 1 % des vendeurs | 26,2 % |
| Indice de Gini | 0,791 |
| HHI (0 à 10 000) | 36 |
| Vendeurs réalisant 80 % du GMV (classe A de Pareto) | 540 (17,7 % des vendeurs) |
| Part du GMV des vendeurs de l'État le plus important | SP : 63,8 % |

Figure : `figures/fig_q77_concentration.png` (courbe de Lorenz et Pareto des 100 premiers vendeurs).

**Réponse :** Le GMV est inégalement réparti entre les vendeurs (Gini de 0,79) : 540 vendeurs sur 3 053, soit 17,7 %, font 80 % du GMV, et le top 1 % en fait plus du quart. En revanche, aucun vendeur ne domine : le HHI de 36 est très inférieur au seuil usuel de concentration (1 500), et le top 10 ne pèse que 13,2 %. Le risque de dépendance à un vendeur est donc faible. La concentration est surtout géographique : 63,8 % du GMV vient de vendeurs de l'État de São Paulo. Les vendeurs stratégiques sont les 540 vendeurs de classe A, listés dans `q77_vendeurs_gmv.csv` avec leur rang, leur part et leur part cumulée.

## Q78. Score multicritère normalisé des vendeurs

**Construction.** Le score va de 0 à 100 : 40 % ventes (GMV), 30 % logistique (moyenne du taux de livraison à temps et du délai de préparation inversé), 30 % satisfaction (note moyenne). Chaque critère est normalisé par son **rang percentile**, car le GMV est très asymétrique : un min-max écraserait presque tous les vendeurs près de zéro.

| Mesure | Valeur |
| --- | --- |
| Vendeurs classés (≥ 30 commandes livrées) | 615 sur 3 053 |
| Part du GMV couverte par les vendeurs classés | 76,4 % |
| Score moyen ; écart type | 50,1 ; 17,0 |
| Spearman ventes-logistique | −0,13 |
| Spearman ventes-satisfaction | −0,10 |
| Spearman logistique-satisfaction | 0,56 |

Figure : `figures/fig_q78_score_vendeurs.png`. Résultats complets : `q78_score_vendeurs.csv` (rang, score, composantes, segment « performant », « standard » ou « à surveiller »).

**Réponse :** Les 615 vendeurs classés couvrent 76,4 % du GMV : le score s'applique à l'essentiel de l'activité, mais pas aux vendeurs trop petits pour être notés de façon fiable. Les trois critères ne vont pas dans le même sens. La logistique et la satisfaction sont liées (0,56), ce qui est attendu puisque les retards coûtent des points de satisfaction (Partie 9). Les ventes sont faiblement et négativement liées aux deux autres critères (−0,13 et −0,10) : les plus gros vendeurs ne sont pas meilleurs en livraison ni en satisfaction. Un classement sur le seul GMV masquerait donc des problèmes de service, ce qui justifie le score multicritère.

## Q79. Pondérations et analyse de sensibilité

**Justification des pondérations.** Le poids de 40 % sur les ventes reflète l'objectif commercial d'Olist (croissance du GMV). Les 60 % restants sont répartis à égalité entre logistique et satisfaction, deux dimensions de l'expérience client qui ne sont pas hiérarchisées par les données. Ce choix est une hypothèse à faire valider par les directions.

**Méthode.** Le classement de base est comparé à celui de 66 scénarios de poids (grille de pas 0,1, de 0 à 1, somme égale à 1) par le coefficient de Spearman et par le recouvrement du top 10 % (62 vendeurs). Trois normalisations sont aussi comparées : rang percentile, min-max winsorisé (5 % à 95 %) et z-score du log.

| Mesure | Valeur |
| --- | --- |
| Spearman vs classement de base, sur les 66 scénarios : minimum ; médiane | 0,57 ; 0,82 |
| Recouvrement du top, sur les 66 scénarios : médian ; minimum | 58 % ; 26 % |
| Scénarios à ± 0,1 de la base : Spearman minimum | 0,96 |
| Scénarios à ± 0,1 de la base : recouvrement du top minimum | 81 % |
| Min-max winsorisé : Spearman ; recouvrement du top | 0,93 ; 50 % |
| Vendeurs du top de base dont l'amplitude de rang reste < 20 % de l'effectif | 16 % |

Figure : `figures/fig_q79_sensibilite.png`. Fichiers : `q79_sensibilite_poids.csv`, `q79_scenarios_extremes.csv`, `q79_sensibilite_normalisation.csv`, `q79_stabilite_vendeurs.csv`.

**Réponse :** Le classement est **stable autour des poids de base** : si chaque poids varie de ±0,1, le Spearman reste d'au moins 0,96 et au moins 81 % du top est conservé. Il est **sensible aux poids extrêmes**, car la grille inclut des scénarios comme 100 % ventes ou 100 % satisfaction, qui donnent des classements très différents (Spearman minimum de 0,57, recouvrement minimum de 26 %). Le chiffre de 16 % de vendeurs au rang stable doit être lu dans ce contexte : il mesure l'amplitude sur toute la grille, extrêmes compris. Pour la normalisation, le min-max winsorisé garde l'ordre général (Spearman de 0,93) mais ne retrouve que 50 % du top. Le winsorisage à 95 % crée des ex aequo parmi les plus gros vendeurs, ce qui déplace la frontière du top. Conclusion : le classement est fiable pour repérer les vendeurs performants ou à surveiller, mais l'ordre exact entre vendeurs voisins dépend des pondérations et ne doit pas être sur-interprété.

## Q80. Moyens de paiement et mensualités

| Mesure | Valeur |
| --- | --- |
| Part des montants : carte de crédit | 78,5 % |
| Part des montants : boleto | 18,0 % |
| Part des montants : voucher | 2,2 % |
| Part des montants : carte de débit | 1,3 % |
| Carte de crédit : mensualités moyennes | 3,51 |
| Carte de crédit : séquences à plus d'une mensualité | 66,9 % |
| Commandes payées avec plusieurs moyens | 2,3 % |
| Mensualités moyennes, tranche < 50 BRL | 1,52 |
| Mensualités moyennes, tranche > 1 000 BRL | 6,58 |
| État aux mensualités moyennes les plus élevées | PB (3,87) |
| État aux mensualités moyennes les plus faibles | SP (2,69) |
| État avec la plus forte part de boleto | TO (27,4 %) |

Figure : `figures/fig_q80_paiements.png`. Fichiers : `q80_repartition_moyens.csv` (indicateur 58), `q80_par_tranche_montant.csv`, `q80_par_etat.csv`.

**Réponse :** La carte de crédit domine (78,5 % des montants) et le boleto arrive en second (18,0 %). Les paiements à crédit sont la norme : deux tiers des séquences par carte sont étalés et la moyenne est de 3,51 mensualités. Les mensualités augmentent fortement avec le montant, de 1,52 sous 50 BRL à 6,58 au-delà de 1 000 BRL : l'étalement sert à financer les achats élevés. Les régions diffèrent : les clients de PB étalent le plus (3,87) et ceux de SP le moins (2,69), tandis que le boleto pèse 27,4 % à TO. Le paiement multiple reste marginal (2,3 % des commandes).

## Q81. Rapprochement financier au grain commande

Pour chaque commande, on compare la somme des paiements au total articles + transport, après agrégation séparée de chaque côté.

| Mesure | Valeur |
| --- | --- |
| Commandes avec articles et paiements (statuts valides) | 98 198 |
| Part équilibrée (écart ≤ 0,01 BRL) | 99,69 % |
| Commandes en écart | 301 |
| Somme des paiements | 15 738 221,95 BRL |
| Somme articles + transport | 15 735 383,57 BRL |
| Écart net | 2 838,38 BRL (0,018 %) |
| Écart médian ; écart maximal en valeur absolue | 5,41 ; 182,81 BRL |
| Commandes avec articles mais sans paiement | 1 |
| Commandes avec paiement mais sans article | 8 |

**Investigation des écarts**

| Test | Résultat |
| --- | --- |
| Écart positif (paiements > articles + transport) : 1 mensualité | 0,06 % des commandes |
| Écart positif : plusieurs mensualités | 0,51 % des commandes |
| Moyen principal avec le plus d'écart net | credit_card : 2 877,19 BRL |
| Commandes en écart : sans voucher ; avec voucher | 0,39 % ; 0,29 % |

Figure : `figures/fig_q81_rapprochement.png`. Fichiers : `q81_synthese_rapprochement.csv` (indicateur 59), `q81_top100_ecarts.csv`, `q81_ecart_selon_mensualites.csv`, `q81_ecart_selon_moyen.csv`, `q81_ecart_selon_voucher.csv`, `q81_ecart_par_etat.csv`.

**Réponse :** Le rapprochement est quasi parfait : 99,69 % des commandes sont équilibrées au centime près et l'écart net est de 0,018 % du montant, ce qui retrouve le résultat de la Partie 2 sur un périmètre qui exclut les commandes annulées et indisponibles. Les 8 commandes avec paiement mais sans article correspondent aux statuts « created » (5), « invoiced » (2) et « shipped » (1) de la Partie 2. Les 603 commandes « unavailable » et 164 « canceled » ne sont plus dans le périmètre. L'hypothèse des **intérêts de mensualités est soutenue, mais faiblement** : les écarts positifs sont huit fois plus fréquents avec plusieurs mensualités (0,51 % contre 0,06 %), et l'écart net est presque entièrement porté par la carte de crédit. Cette cause ne concerne toutefois qu'une petite part des commandes : elle n'explique pas à elle seule les 301 écarts. Les vouchers n'expliquent rien (0,29 % d'écarts avec voucher, 0,39 % sans). Les écarts résiduels sont à traiter comme des anomalies de données à signaler et non à corriger, car leur origine (remises, arrondis, frais) n'est pas documentée dans les fichiers.

## Q82. Recommandations

Classement selon l'impact et la faisabilité.

| Priorité | Recommandation | Impact | Faisabilité | Appui |
| --- | --- | --- | --- | --- |
| 1 | Suivre les vendeurs du segment « à surveiller » (20 % les plus bas du score) avec un plan d'action sur la préparation et la satisfaction ; ne pas se limiter au GMV pour juger un vendeur | Élevé | Élevée (données déjà disponibles) | Q78 : les ventes sont faiblement liées à la logistique et à la satisfaction |
| 2 | Protéger les 540 vendeurs de classe A (contrats, support dédié) : ils portent 80 % du GMV | Élevé | Moyenne | Q77 |
| 3 | Réduire la dépendance géographique en recrutant des vendeurs hors de SP (63,8 % du GMV) | Élevé | Faible à moyenne (long terme) | Q77 |
| 4 | Maintenir et promouvoir le paiement en plusieurs fois pour les paniers supérieurs à 200 BRL, où les mensualités moyennes montent (jusqu'à 6,58) | Moyen | Élevée | Q80 |
| 5 | Pour les États à forte part de boleto (TO : 27,4 %), faciliter le paiement par carte ou prévoir un rappel de paiement | Moyen | Moyenne | Q80 |
| 6 | Ajouter un contrôle automatique de rapprochement au grain commande dans l'ETL et journaliser les 301 écarts ; documenter l'origine des écarts avec le prestataire de paiement | Moyen | Élevée | Q81 |
| 7 | Valider avec les directions les pondérations du score, car l'ordre exact entre vendeurs voisins en dépend | Moyen | Élevée | Q79 |

## Conclusion

Le GMV est inégalement réparti entre les vendeurs, mais sans dépendance à un vendeur en particulier. La concentration est surtout géographique (SP). Le score multicritère donne un classement stable autour de ses poids de base et utile pour repérer les vendeurs à surveiller. Les paiements sont dominés par la carte de crédit étalée, avec des mensualités qui croissent avec le montant. Le rapprochement financier est quasi parfait (99,69 %), avec des écarts résiduels faibles dont l'hypothèse des intérêts de mensualités n'explique qu'une partie.

**Limites.**
- Le score ne couvre que les vendeurs avec au moins 30 commandes livrées à un seul vendeur (615 vendeurs, 76,4 % du GMV).
- Les pondérations (40/30/30) et le seuil de 30 commandes sont des hypothèses à valider.
- Les fichiers ne contiennent ni coûts ni marges : la rentabilité d'un vendeur n'est pas mesurable.
- Le score et les écarts de paiement décrivent des associations, pas des causes.

## Annexe : exécution

```
python etl/analyse_partie10.py --db postgresql://postgres:MOT_DE_PASSE@localhost:5432/olist_dw
```

Options : `--min-commandes` (défaut 30), `--w-ventes`, `--w-logistique`, `--w-satisfaction` (somme égale à 1), `--table-paiements` (défaut `clean_final.payments`). Le script est en lecture seule sur la base.
