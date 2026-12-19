# Partie 7 : analyse commerciale et produits (Q60 à Q64)

Script : `etl/analyse_partie7.py`. Source : schéma `dw` (`fact_ventes`, `dim_produit`, `dim_date`). Résultats : `resultats/partie7/`.

## Méthode

| Choix | Valeur |
|---|---|
| GMV | somme de `price` hors transport, tous statuts (comme l'indicateur 35) |
| Fenêtre exploitable | 2017-01 à 2018-08 (20 mois ; 2016 quasi vide, septembre et octobre 2018 incomplets) |
| Périodes comparables | janvier-août 2017 contre janvier-août 2018 |
| Date retenue | date d'achat de la commande |

## Q60 : évolution du GMV et saisonnalité

| Mesure | 2017 (janv.-août) | 2018 (janv.-août) | Variation |
|---|---|---|---|
| GMV (BRL) | 3 113 000,32 | 7 385 905,80 | **+137,3 %** |
| Commandes avec articles | 22 693 | 53 774 | +137 % |
| Panier moyen (BRL) | 137,18 | 137,35 | stable |

La croissance vient **entièrement du volume** : le panier moyen ne bouge pas. La tendance de fond est d'environ **+8,4 % par mois**.

**Saisonnalité** : indice mensuel = GMV du mois divisé par la tendance log-linéaire, moyenné par mois calendaire (1 = niveau moyen).

| Mois | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Indice | 0,80 | 0,87 | 1,06 | 0,96 | 1,07 | 0,85 | 0,86 | 0,85 | 1,09 | 1,07 | **1,50** | 1,02 |
| Observations | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 1 | 1 | 1 | 1 |

- **Novembre** est le pic (1,50). Le meilleur jour est le **24/11/2017 (Black Friday) : 152 654 BRL**.
- **Janvier** est le creux (0,80). Juin à août restent sous la tendance (0,85 à 0,86). Mars et mai sont les mois les plus forts du premier semestre (1,06 et 1,07).
- **Limite** : de septembre à décembre, un seul exemplaire de chaque mois est observé. Le pic de novembre est donc un effet Black Friday ponctuel, qu'on ne peut pas distinguer d'une vraie saisonnalité annuelle.

## Q61 : contribution à la croissance et Pareto

Variation totale du GMV (janvier-août 2018 contre 2017) : **4 272 905,48 BRL**.

| Rang | Catégorie | Variation (BRL) | Croissance | Part de la variation totale |
|---|---|---|---|---|
| 1 | health_beauty | 524 321 | +211 % | 12,3 % |
| 2 | watches_gifts | 498 604 | +237 % | 11,7 % |
| 3 | sports_leisure | 305 003 | +134 % | 7,1 % |
| 4 | computers_accessories | 283 887 | +128 % | 6,6 % |
| 5 | bed_bath_table | 278 218 | +107 % | 6,5 % |
| 6 | housewares | 265 902 | +198 % | 6,2 % |
| 7 | auto | 214 668 | +161 % | 5,0 % |
| 8 | furniture_decor | 205 757 | +114 % | 4,8 % |
| 9 | baby | 186 012 | +263 % | 4,4 % |
| 10 | construction_tools_construction | 120 736 | +3 330 % | 2,8 % |

- Le **top 5 porte 44,2 %** de la croissance : elle est **diffuse**, sans catégorie dominante.
- Les catégories qui **décrochent** par rapport au marché : `cool_stuff` (+12 %, alors que c'est la 7e catégorie par GMV total), `perfumery` (+44 %), `toys` (+42 %), `garden_tools` (+47 %). `home_confort` recule de 4,5 %.
- Les catégories à **fort potentiel sur petite base** : `construction_tools_construction` (3 626 puis 124 362 BRL), `small_appliances_home_oven_and_coffee` (181 puis 46 624 BRL), `home_appliances_2` (+598 %).
- Les baisses en valeur absolue sont négligeables (`market_place` : -7 715 BRL, soit -0,2 % de la variation totale).
- Au niveau produit, les produits absents de janvier-août 2017 expliquent **136 %** de la variation (les produits déjà présents reculent en cumul). La croissance passe donc par l'**élargissement du catalogue**. Comme la plupart des produits se vendent 1 ou 2 fois, l'attribution produit par produit reste bruitée.

**Pareto** : **18 catégories sur 74 (24,3 %)** font 80 % du GMV. Au niveau produit, **8 536 produits sur 32 951 (25,9 %)** en font 80 % : concentration moins forte que la règle 80/20, avec une longue traîne de petits produits.

## Q62 : classification ABC-XYZ

- **ABC** : sur le GMV de la fenêtre. A = jusqu'à 80 % cumulés, B = 80 à 95 %, C = au-delà.
- **XYZ** : coefficient de variation (CV) des quantités mensuelles sur 20 mois (mois sans vente = 0). X si CV ≤ 0,5 ; Y si CV ≤ 1 ; Z au-delà.

**Catégories (74)**

| Classe | Catégories | Part du GMV | Exemples |
|---|---|---|---|
| AX | 10 | 43,1 % | bed_bath_table, sports_leisure, furniture_decor, cool_stuff, housewares, garden_tools, baby, perfumery, telephony, pet_shop |
| AY | 7 | 36,5 % | health_beauty, watches_gifts, computers_accessories, auto, toys, office_furniture, stationery |
| AZ | 1 | 1,6 % | computers |
| BX | 6 | 4,9 % | small_appliances, fashion_bags_accessories, luggage_accessories, furniture_living_room, fixed_telephony, air_conditioning |
| BY | 9 | 8,1 % | musical_instruments, electronics, consoles_games, home_confort... |
| BZ | 1 | 1,1 % | construction_tools_construction |
| CX | 1 | 0,2 % | market_place |
| CY | 19 | 2,8 % | |
| CZ | 20 | 1,7 % | |

- **Stratégiques (AX, AY, BX) : 23 catégories, 84,5 % du GMV.** Ce sont celles à sécuriser en priorité (stock, disponibilité, qualité de service).
- **À demande irrégulière (AZ, BZ) : `computers`** (203 unités sur 13 mois, tickets élevés) et **`construction_tools_construction`**. Pour cette dernière, le CV élevé (1,06) vient de la forte montée en charge, pas d'une demande erratique.
- **Longue traîne irrégulière (CZ) : 20 catégories, 1,7 % du GMV**, candidates au désassortiment ou à un traitement à la commande.

**Produits** : AY 68 (4,5 % du GMV), AZ 8 415 (75,5 %), BY 2, BZ 11 247 (15,0 %), CZ 13 055 (5,0 %). Seuls 68 produits sont « stratégiques » et aucun n'est X : la demande par produit est trop faible pour être régulière (**20 963 produits ne se vendent qu'un seul mois, 6 129 au moins trois mois**). La lecture exploitable se fait donc **au niveau catégories**.

**Limite** : la plateforme croît de 8,4 % par mois, ce qui gonfle le CV. Des classes X ou Y plus généreuses seraient obtenues avec un CV calculé après retrait de la tendance.

## Q63 : associations entre catégories

- 98 666 commandes ont des articles. **9,94 %** en ont plusieurs, **3,28 %** ont plusieurs produits distincts, **0,80 %** (786) plusieurs catégories. Le panier multi-catégories est donc très rare.
- Support, confiance et lift sont calculés sur les **727 paniers multi-catégories** (hors `not_specified`). Sur toutes les commandes, plus de 99 % sont mono-catégorie : le lift serait écrasé (≈ 0,1) et ne mesurerait plus l'affinité. `support_tous_paniers` donne la fréquence rapportée à toutes les commandes (au plus 0,04 %).
- Définitions : support = n(A et B) / paniers ; confiance (A vers B) = n(A et B) / n(A) ; lift = confiance / (n(B) / paniers). Lift > 1 : association plus forte que le hasard.

Règles retenues (lift > 1,5 et confiance ≥ 5 %), 14 au total ; les plus fortes :

| A vers B | Commandes | Confiance | Lift |
|---|---|---|---|
| home_confort vers bed_bath_table | 43 | 86 % | **3,16** |
| perfumery vers health_beauty | 12 | 46 % | **4,79** |
| toys vers baby | 19 | 38 % | 2,97 |
| cool_stuff vers baby | 20 | 30 % | 2,37 |
| construction_tools_lights vers furniture_decor | 11 | 61 % | 2,19 |
| sports_leisure vers health_beauty | 14 | 21 % | 2,17 |
| home_construction vers furniture_decor | 13 | 50 % | 1,79 |

Contre-exemples : `furniture_decor` + `bed_bath_table` (70 commandes, la paire la plus fréquente) n'a qu'un lift de 1,3, et `furniture_decor` + `housewares` (24 commandes) un lift de 0,8. Ces catégories sont grosses : elles se croisent surtout par leur taille.

**Limite** : les effectifs sont faibles (11 à 70 commandes), donc les lifts sont instables. Ces règles désignent des pistes à tester, pas des certitudes. Aucune causalité n'est établie.

## Q64 : actions de vente croisée et de développement commercial

| Priorité | Action | Appui dans les données | Impact | Faisabilité |
|---|---|---|---|---|
| 1 | Suggérer `bed_bath_table` sur les fiches `home_confort`, et proposer un lot linge de maison + confort | confiance 86 %, lift 3,16 ; `home_confort` recule de 4,5 % | moyen | forte |
| 2 | Proposer `health_beauty` aux acheteurs de `perfumery`, et des coffrets soin + parfum | lift 4,79 ; `health_beauty` est la 1re catégorie en GMV et en croissance ; `perfumery` ralentit (+44 %) | fort | forte |
| 3 | Créer un univers « enfant » : kits `baby` + `toys` + `cool_stuff` | lifts de 2,4 à 3,0 ; `toys` (+42 %) et `cool_stuff` (+12 %) stagnent | moyen | forte |
| 4 | Parcours « bien-être » : `sports_leisure` + `health_beauty` | lift 2,17, 14 commandes | moyen | forte |
| 5 | Packs « rénovation » : `construction_tools_lights` et `home_construction` avec `furniture_decor` | lifts 1,8 à 2,2, effectifs très faibles : à tester d'abord | faible | moyenne |
| 6 | Multi-packs et remises sur quantité | 6,7 % des commandes contiennent plusieurs unités du même produit (6 567 sur 98 666) | moyen | forte |
| 7 | Poursuivre l'élargissement du catalogue et renforcer les catégories émergentes (`construction_tools_construction`, `small_appliances_home_oven_and_coffee`, `home_appliances_2`) | les produits nouveaux expliquent la croissance ; ces catégories partent de petites bases | fort | moyenne |
| 8 | Calendrier commercial : préparer stock et logistique avant novembre (indice 1,50) ; lancer des campagnes en janvier et de juin à août (0,80 à 0,86) | indices saisonniers | fort | forte |
| 9 | Sécuriser en priorité les 23 catégories stratégiques et revoir l'assortiment des 20 catégories CZ (1,7 % du GMV) | classification ABC-XYZ | fort | moyenne |

Chaque recommandation de vente croisée devrait passer par un test A/B avant déploiement, vu les faibles effectifs.

## Validation

| Contrôle | Résultat |
|---|---|
| Variation totale = GMV 2018 - GMV 2017 | 7 385 905,80 - 3 113 000,32 = 4 272 905,48, OK |
| Catégories ABC-XYZ : somme des classes | 10+7+1+6+9+1+1+19+20 = 74, OK |
| Produits ABC-XYZ : classés ; non vendus dans la fenêtre | 32 787 ; 164 (sur 32 951) |
| Confiance recalculée : home_confort vers bed_bath_table | 43 / 50 = 0,86, OK |
| Lift recalculé : home_confort vers bed_bath_table | 43 x 727 / (50 x 198) = 3,158, OK |
| Support recalculé : home_confort + bed_bath_table | 43 / 727 = 0,0591, OK |
| Panier moyen 2017 puis 2018 | 137,18 puis 137,35, cohérent avec l'indicateur 41 (137,75 sur toute la période) |
