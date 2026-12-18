# Partie 6 : catalogue des KPI en DAX (Q35 à Q59)

Pour chaque KPI : définition métier, grain, filtres, formule DAX, méthode de validation.
Table de mesures : `Mesures`. Dossier d'affichage conseillé : `Partie 6 - KPI`.

Cette version est alignée sur le modèle réel de `olist_bi_part1.pbix` (lu directement : 21 tables, 40 mesures, 28 relations dont 3 relations automatiques de date). Toutes les valeurs de référence ci-dessous ont été recalculées à partir des données importées dans le modèle.

## 0. À lire avant de coller le DAX

### 0.1 Ce que contient réellement le modèle

| Objet | Constat | Conséquence |
| --- | --- | --- |
| `dim_client` | 96 097 lignes = 96 096 personnes + la ligne `-1` (inconnu). **Une ligne par personne**, pas de SCD2 | `DISTINCTCOUNT(fact_commandes[client_key])` donne directement 96 096. Pas de `CROSSFILTER` nécessaire |
| `fact_commandes` | Contient déjà `nb_commandes`, `nb_articles`, `gmv`, `delai_livraison_jours`, `retard_jours`, `livree_a_temps` et les drapeaux `dq_*` | Q51 à Q53 se calculent sans colonne supplémentaire |
| `fact_commandes` | **N'a pas** de délai d'approbation, de préparation ni de transport (seulement les clés de dates, au jour) | Q50 exige 3 colonnes à ajouter au DW : voir `dw_ajout_delais_q50.sql` |
| `dim_statut_commande` | Porte `order_status` et un indicateur `est_exclu_gmv` (vrai pour `canceled` et `unavailable`) | Le statut se filtre directement, sans `TREATAS`. `GMV hors annulées` devient une ligne |
| `fact_evaluations` | Porte `est_negative`, `is_latest_review_of_order`, `dq_avant_achat` | Q55 et Q56 simples |
| `dim_date` | 2016-01-01 à 2020-12-31 ; `est_periode_complete` couvre **oct. 2016 à sept. 2018** | Septembre 2018 ne compte que 145 BRL de GMV : il est incomplet. À corriger (voir 0.3) |

### 0.2 Mesures de la Partie 5 conservées telles quelles

`GMV`, `Transport`, `Paiements`, `Nb commandes`, `Nb articles`, `GMV commandes`, `Commandes avec article`, `GMV livré`, `Nb évaluations`, `Score moyen`, `Panier moyen`, `GMV mois précédent`, `GMV MoM %`, `GMV année précédente`, `GMV YoY %`, `GMV YTD`, `GMV glissant 12 mois`, `GMV moyen par client`, `Ratio transport moyen par article`.

Le catalogue précédent redéfinissait `Nb commandes`, `Panier moyen` et `GMV livré` avec d'autres noms de tables : **ne les recréez pas**, ce serait des doublons.

### 0.3 Quatre points à régler

1. **Définition du GMV.** Le GMV validé (13 591 643,70) est brut : il inclut les commandes annulées et indisponibles. La Partie 1 parle de GMV « hors commandes annulées ou indisponibles ». Le poids de l'écart est de 97 242,96 BRL (0,72 %, 467 commandes). Recommandation : garder `GMV` comme KPI 35 (« brut », comme l'énoncé), ajouter `GMV hors annulées` en variante, et écrire la décision dans le rapport.
2. **Période complète.** Le flag `est_periode_complete` marque septembre 2018 comme complet alors qu'il n'a que 145 BRL de ventes. Pour les visuels MoM, YoY et cohortes, restreindre à **janvier 2017 – août 2018** (la mesure de rétention ci-dessous utilise déjà 201808 comme borne).
3. **Arrondis flottants.** Les colonnes monétaires du modèle sont en `Float64`. Une différence de 0,01 BRL devient 0,0100000000002 et dépasse le seuil : en comparant directement on trouve **381** commandes en écart au lieu de **303**. Toujours faire `ROUND ( …, 2 )` avant un test de seuil (Q59).
4. **Heure automatique.** Le modèle contient 3 tables `LocalDateTable_…` créées par l'option « Heure/date automatique » (sur `achat_ts`, `livraison_ts`, `estimee_ts`). Elles ne servent à rien ici : désactiver l'option dans Fichier > Options > Chargement des données (utile pour la Partie 12).

---

## Q35 : Volume d'affaires brut (GMV) hors transport

- **Définition** : somme des prix des articles, hors transport.
- **Grain** : article. **Filtres** : contexte ; aucun filtre de statut dans la mesure de base.

```daxref
-- Existante (Partie 5)
GMV = SUM ( fact_ventes[price] )
```

```dax
-- Variante Partie 1
GMV hors annulées =
CALCULATE ( [GMV], dim_statut_commande[est_exclu_gmv] = FALSE () )
```

- **Référence** : `GMV` = 13 591 643,70 ; `GMV hors annulées` = 13 494 400,74.
- **Validation** : SQL Q35 et Q35 bis.

## Q36 : Montant des ventes livrées

```daxref
-- Existante (Partie 5)
GMV livré =
CALCULATE ( [GMV], dim_statut_commande[order_status] = "delivered" )
```

- **Grain** : article, filtré par le statut de la commande.
- **Référence** : 13 221 498,11. **Validation** : SQL Q36.

## Q37 : Montant total des frais de transport

```daxref
-- Existante
Transport = SUM ( fact_ventes[freight_value] )
```

- **Référence** : 2 251 909,54. **Validation** : SQL Q37.

## Q38 : Montant total des paiements enregistrés

```daxref
-- Existante
Paiements = SUM ( fact_paiements[payment_value] )
```

- **Grain** : séquence de paiement. **Référence** : 16 008 872,12. **Validation** : SQL Q38.
- Ne jamais comparer ce total à `GMV + Transport` sans restreindre le périmètre (voir Q59).

## Q39 : Commandes distinctes et commandes livrées

- **Grain** : commande (`nb_commandes` vaut 1 sur chaque ligne de `fact_commandes`).

```daxref
-- Existantes
Nb commandes           = SUM ( fact_commandes[nb_commandes] )     -- 99 441
Commandes avec article = CALCULATE ( [Nb commandes], fact_commandes[nb_articles] > 0 )   -- 98 666
```

```dax
Nb commandes livrées =
CALCULATE ( [Nb commandes], dim_statut_commande[order_status] = "delivered" )
```

- **Référence** : 99 441 ; 96 478 livrées ; 98 666 avec article. Les 775 commandes sans article sont surtout `unavailable` et `canceled`.
- **Validation** : SQL Q39.

## Q40 : Nombre d'articles vendus

```daxref
-- Existante
Nb articles = SUM ( fact_ventes[quantite] )                        -- 112 650
```

- **Référence** : 112 650 (`quantite` vaut 1 partout). **Validation** : SQL Q40.

## Q41 : Panier moyen par commande

- **Définition** : GMV / commandes **du même périmètre** (celles qui ont des articles).

```daxref
-- Existante : correcte, ne pas modifier
Panier moyen =
VAR Gmv = [GMV commandes]
VAR Cmd = [Commandes avec article]
RETURN DIVIDE ( Gmv, Cmd )
```

- **Référence** : 137,75 (la variante naïve ÷ 99 441 donnerait 136,68). **Validation** : SQL Q41.

## Q42 : Croissance mensuelle (MoM) et annuelle (YoY)

```daxref
-- Existantes : GMV mois précédent, GMV MoM %, GMV année précédente, GMV YoY %
```

- **Grain** : mois. Le YoY n'a de sens que de janvier à août 2018 (2016 est quasi vide : 10,90 BRL en décembre 2016).
- **Référence (mai 2018)** : MoM −0,0001 ; YoY +0,9691 (déjà validés en Q34).
- **Validation** : SQL Q42.

## Q43 : GMV cumulé YTD et glissant sur 12 mois

```daxref
-- Existantes : GMV YTD, GMV glissant 12 mois
```

- **Référence** : YTD à fin juin 2018 = 5 635 712,25 ; glissant à fin août 2018 = 10 428 712,46.
- **Attention** : dans une carte sans filtre de date, `MAX ( dim_date[date_complete] )` vaut le 31/12/2020 et le glissant est faux. Afficher ces mesures par mois, et seulement à partir de décembre 2017 pour le glissant.
- **Validation** : SQL Q43.

## Q44 : Taux d'annulation

```dax
Nb commandes annulées =
CALCULATE ( [Nb commandes], dim_statut_commande[order_status] = "canceled" )

Taux d'annulation = DIVIDE ( [Nb commandes annulées], [Nb commandes] )

-- Option
Taux d'indisponibilité =
DIVIDE ( CALCULATE ( [Nb commandes], dim_statut_commande[order_status] = "unavailable" ), [Nb commandes] )
```

- **Référence** : 625 / 99 441 = 0,6285 % (609 commandes `unavailable`). **Validation** : SQL Q44.

## Q45 : Clients uniques et clients actifs

- **Définition** : personnes distinctes ayant commandé dans la période ; actifs = au moins une commande dans les 12 mois qui se terminent à la fin de la période.
- **Grain** : personne.

```dax
Clients uniques = DISTINCTCOUNT ( fact_commandes[client_key] )

Clients actifs 12 mois =
CALCULATE (
    [Clients uniques],
    DATESINPERIOD ( dim_date[date_complete], MAX ( dim_date[date_complete] ), -12, MONTH )
)
```

- **Référence** : 96 096 ; actifs fin août 2018 (1ᵉʳ sept. 2017 au 31 août 2018) = 74 030. **Validation** : SQL Q45.
- Le seuil de 12 mois est un choix à justifier ; il peut être paramétré avec un What-if.

## Q46 : Nouveaux clients et clients récurrents

- **Définition** : nouveau = première commande observée dans la période ; récurrent = client actif dans la période dont la première commande est antérieure.
- **Grain** : personne. Trois colonnes calculées à créer **dans `fact_commandes`** (Modélisation > Nouvelle colonne) :

```daxcol
date_1er_achat_key =
CALCULATE (
    MIN ( fact_commandes[date_achat_key] ),
    ALLEXCEPT ( fact_commandes, fact_commandes[client_key] )
)

mois_cohorte = INT ( fact_commandes[date_1er_achat_key] / 100 )          -- aaaamm

rang_mois =
VAR a = fact_commandes[date_achat_key]
VAR f = fact_commandes[date_1er_achat_key]
RETURN
    ( INT ( a / 10000 ) - INT ( f / 10000 ) ) * 12
        + ( MOD ( INT ( a / 100 ), 100 ) - MOD ( INT ( f / 100 ), 100 ) )
```

```dax
Nouveaux clients =
CALCULATE ( [Clients uniques], fact_commandes[rang_mois] = 0 )

Clients récurrents = [Clients uniques] - [Nouveaux clients]
```

Ces mesures respectent tous les filtres (période, État, statut), car elles s'appuient sur `fact_commandes`.

- **Référence** : mars 2018 = 7 115 clients, dont 6 965 nouveaux et 150 récurrents ; somme des nouveaux sur toute la période = 96 096.
- **Validation** : SQL Q46 (nouveaux + récurrents = uniques à chaque mois).

## Q47 : Taux de réachat et fréquence moyenne d'achat

```dax
Clients avec 2+ commandes =
COUNTROWS ( FILTER ( VALUES ( fact_commandes[client_key] ), [Nb commandes] >= 2 ) )

Taux de réachat = DIVIDE ( [Clients avec 2+ commandes], [Clients uniques] )

Fréquence moyenne d'achat = DIVIDE ( [Nb commandes], [Clients uniques] )
```

- **Référence (toute période)** : 2 997 clients ; 3,12 % ; fréquence 1,0348. Sur une période courte le taux est mécaniquement plus bas.
- **Validation** : SQL Q47.

## Q48 : Valeur historique moyenne par client

- **Définition** : GMV cumulé depuis le début ÷ clients ayant acheté des articles.

```dax
Clients acheteurs = DISTINCTCOUNT ( fact_ventes[client_key] )

Valeur historique moyenne par client =
DIVIDE (
    CALCULATE ( [GMV], REMOVEFILTERS ( dim_date ) ),
    CALCULATE ( [Clients acheteurs], REMOVEFILTERS ( dim_date ) )
)
```

- **Référence** : 142,44 BRL (13 591 643,70 / 95 420 clients acheteurs). Ce n'est pas 141,44 (÷ 96 096) : 676 clients n'ont aucune commande avec article. La mesure `GMV moyen par client` de la Partie 5 donne la même valeur.
- **Validation** : SQL Q48.

## Q49 : Taux de rétention par cohorte

- **Définition** : pour chaque cohorte (mois de première commande), part des clients qui recommandent exactement k mois plus tard.
- **Grain** : personne × mois depuis la 1ʳᵉ commande. Utilise les colonnes `mois_cohorte` et `rang_mois` de Q46.

```dax
Taille de cohorte =
CALCULATE ( [Clients uniques], fact_commandes[rang_mois] = 0 )

Rétention cohorte =
VAR finObs   = 201808                         -- dernier mois complet de données
VAR cohorte  = SELECTEDVALUE ( fact_commandes[mois_cohorte] )
VAR k        = SELECTEDVALUE ( fact_commandes[rang_mois] )
VAR idxCoh   = INT ( cohorte / 100 ) * 12 + MOD ( cohorte, 100 )
VAR idxFin   = INT ( finObs / 100 ) * 12 + MOD ( finObs, 100 )
RETURN
    IF (
        NOT ISBLANK ( cohorte ) && NOT ISBLANK ( k ) && idxCoh + k <= idxFin,
        DIVIDE ( [Clients uniques], [Taille de cohorte] )
    )
```

Matrice : lignes = `fact_commandes[mois_cohorte]`, colonnes = `fact_commandes[rang_mois]`, valeurs = `Rétention cohorte`. La garde sur `finObs` masque les cases non observables (réponse à Q69). Masquer les cohortes antérieures à 201701 (quelques centaines de clients).

- **Référence** : cohorte janvier 2018 = 7 025 clients, 24 reviennent au mois +1 (0,34 %), 27 au mois +2.
- **Validation** : SQL Q49 ; la colonne k = 0 vaut 100 % partout.

## Q50 : Délais moyens d'approbation, de préparation et de transport

- **Définition** : approbation = achat → approbation ; préparation = approbation → remise au transporteur ; transport = remise au transporteur → livraison client. En jours décimaux, commandes livrées.
- **Prérequis** : les trois colonnes n'existent pas dans le modèle. Exécuter `dw_ajout_delais_q50.sql`, puis actualiser Power BI. Chaque colonne est NULL quand la chronologie de l'étape est incohérente, comme dans SQL Q50.

```dax
Délai approbation (j) =
CALCULATE ( AVERAGE ( fact_commandes[delai_approbation_j] ), dim_statut_commande[order_status] = "delivered" )

Délai préparation (j) =
CALCULATE ( AVERAGE ( fact_commandes[delai_preparation_j] ), dim_statut_commande[order_status] = "delivered" )

Délai transport (j) =
CALCULATE ( AVERAGE ( fact_commandes[delai_transport_j] ), dim_statut_commande[order_status] = "delivered" )
```

- **Validation** : SQL Q50. Comparer en jours décimaux des deux côtés.

## Q51 : Délai de livraison moyen, médian et 90ᵉ percentile

- **Définition** : achat → livraison client, commandes livrées avec date de livraison (96 470).

```dax
Délai livraison moyen (j) =
CALCULATE ( AVERAGE ( fact_commandes[delai_livraison_jours] ), dim_statut_commande[order_status] = "delivered" )

Délai livraison médian (j) =
CALCULATE ( MEDIAN ( fact_commandes[delai_livraison_jours] ), dim_statut_commande[order_status] = "delivered" )

Délai livraison P90 (j) =
CALCULATE ( PERCENTILE.INC ( fact_commandes[delai_livraison_jours], 0.9 ), dim_statut_commande[order_status] = "delivered" )
```

Le filtre `delivered` est nécessaire : 6 commandes non livrées ont une date de livraison.

- **Référence** : moyenne 12,559 ; médiane 10,22 ; P90 23,10 jours. **Validation** : SQL Q51 (`percentile_cont`).

## Q52 : Taux de livraison à temps et taux de retard

- **Définition** : parmi les commandes livrées avec date de livraison, part livrée au plus tard à la date estimée (comparaison au jour). `livree_a_temps` vaut 1 ou 0, et reste vide si la livraison est inconnue.

```dax
Nb livrées évaluables =
CALCULATE ( COUNT ( fact_commandes[livree_a_temps] ), dim_statut_commande[order_status] = "delivered" )

Nb livrées à temps =
CALCULATE ( SUM ( fact_commandes[livree_a_temps] ), dim_statut_commande[order_status] = "delivered" )

Nb livrées en retard = [Nb livrées évaluables] - [Nb livrées à temps]

Taux livraison à temps = DIVIDE ( [Nb livrées à temps], [Nb livrées évaluables] )
Taux de retard         = DIVIDE ( [Nb livrées en retard], [Nb livrées évaluables] )
```

`COUNT` et `SUM` ignorent les valeurs vides : pas de piège `BLANK = 0`.

- **Référence** : 96 470 évaluables ; 89 936 à temps (93,23 %) ; 6 534 en retard (6,77 %).
- **Validation** : SQL Q52. Période = date d'achat ; pour une analyse par date de livraison, utiliser `USERELATIONSHIP` vers `date_livraison_key`.

## Q53 : Retard moyen des commandes livrées en retard

```dax
Retard moyen (j) =
CALCULATE (
    AVERAGE ( fact_commandes[retard_jours] ),
    dim_statut_commande[order_status] = "delivered",
    fact_commandes[retard_jours] > 0
)
```

- `retard_jours` vaut 0 si à temps, sinon le nombre de jours de retard (entier).
- **Référence** : 10,62 jours. **Validation** : SQL Q53.

## Q54 : Ratio frais de transport / valeur des produits

```dax
Ratio transport / produits = DIVIDE ( [Transport], [GMV] )
```

- **Référence** : 16,57 %. **Validation** : SQL Q54.
- Différent de `Ratio transport moyen par article` (Partie 5), qui moyenne des ratios ligne par ligne.

## Q55 : Score moyen de satisfaction et taux d'évaluations négatives

- **Grain** : évaluation (98 410). La période est la date de **création de l'avis**, pas l'achat.

```daxref
-- Existantes
Score moyen    = AVERAGE ( fact_evaluations[review_score] )
Nb évaluations = SUM ( fact_evaluations[nb_evaluations] )
```

```dax
Taux évaluations négatives =
DIVIDE ( CALCULATE ( [Nb évaluations], fact_evaluations[review_score] <= 2 ), [Nb évaluations] )
```

- **Référence** : 4,0888 ; 98 410 ; 14,63 % (notes 1 et 2).
- **Décision à documenter** : la lineage prévoit `is_latest_review_of_order = 1` et hors `dq_avant_achat = 1`. Ce périmètre donne 98 085 avis, 4,0897, 14,61 %. L'écart est de 0,001 point : retenir les 98 410 avis (cohérent avec la Partie 5) et citer la variante comme contrôle.
- **Validation** : SQL Q55.

## Q56 : Taux de commandes évaluées

- **Grain** : commande. Le numérateur est calculé hors filtre de date d'avis pour rester comparable au dénominateur (date d'achat).

```dax
Nb commandes évaluées =
CALCULATE (
    [Nb commandes],
    TREATAS (
        CALCULATETABLE ( VALUES ( fact_evaluations[order_id] ), REMOVEFILTERS ( dim_date ) ),
        fact_commandes[order_id]
    )
)

Taux de commandes évaluées = DIVIDE ( [Nb commandes évaluées], [Nb commandes] )
```

- **Référence** : 98 128 commandes évaluées sur 99 441 = 98,68 %. **Validation** : SQL Q56.

## Q57 : Vendeurs actifs et contribution des dix premiers

```dax
Vendeurs actifs = DISTINCTCOUNT ( fact_ventes[vendeur_key] )

GMV top 10 vendeurs =
SUMX ( TOPN ( 10, ALLSELECTED ( dim_vendeur[seller_id] ), [GMV], DESC ), [GMV] )

Contribution top 10 =
DIVIDE ( [GMV top 10 vendeurs], CALCULATE ( [GMV], ALLSELECTED ( dim_vendeur ) ) )
```

- **Référence** : 3 095 vendeurs ; top 10 = 1 787 241,74 BRL, soit 13,15 %. **Validation** : SQL Q57.

## Q58 : Répartition des paiements par moyen et mensualités moyennes

```dax
Part du moyen de paiement =
DIVIDE ( [Paiements], CALCULATE ( [Paiements], REMOVEFILTERS ( dim_moyen_paiement ) ) )

Mensualités moyennes = AVERAGE ( fact_paiements[payment_installments] )

Mensualités moyennes (carte) =
CALCULATE ( [Mensualités moyennes], dim_moyen_paiement[payment_type] = "credit_card" )
```

- **Référence** : carte 78,34 % (12 542 084,19), boleto 17,92 %, voucher 2,37 %, débit 1,36 % ; mensualités moyennes 2,854 tous moyens, **3,507 pour la carte** (les autres moyens valent 1).
- **Validation** : SQL Q58.

## Q59 : Écart entre paiements et articles avec transport

- **Définition** : paiements − (prix + transport), **uniquement sur les commandes qui ont à la fois des articles et des paiements**.
- **Piège** : `[Paiements] - [GMV] - [Transport]` donne 165 318,88, un chiffre trompeur : il contient 162 591,95 BRL de paiements de commandes sans article. L'écart réel est de 2 870,39 BRL (≈ 0,02 %).

```dax
Écart paiements vs articles+transport =
VAR communes = INTERSECT ( VALUES ( fact_ventes[order_id] ), VALUES ( fact_paiements[order_id] ) )
VAR p = CALCULATE ( SUM ( fact_paiements[payment_value] ), TREATAS ( communes, fact_paiements[order_id] ) )
VAR a = CALCULATE ( SUM ( fact_ventes[price] ) + SUM ( fact_ventes[freight_value] ), TREATAS ( communes, fact_ventes[order_id] ) )
RETURN p - a

Écart % =
VAR communes = INTERSECT ( VALUES ( fact_ventes[order_id] ), VALUES ( fact_paiements[order_id] ) )
VAR a = CALCULATE ( SUM ( fact_ventes[price] ) + SUM ( fact_ventes[freight_value] ), TREATAS ( communes, fact_ventes[order_id] ) )
RETURN DIVIDE ( [Écart paiements vs articles+transport], a )

-- Légère : drapeau précalculé dans le DW (règle : écart > 0,01 sur commandes avec articles et paiements)
Nb commandes en écart = SUM ( fact_commandes[dq_ecart_paiement] )

-- Coûteuse, pour contrôle : à tester dans DAX Studio (Partie 12). Le ROUND est indispensable.
Nb commandes en écart (calcul) =
VAR t =
    ADDCOLUMNS (
        VALUES ( fact_paiements[order_id] ),
        "@p", CALCULATE ( SUM ( fact_paiements[payment_value] ) ),
        "@a", CALCULATE (
                  SUM ( fact_ventes[price] ) + SUM ( fact_ventes[freight_value] ),
                  TREATAS ( VALUES ( fact_paiements[order_id] ), fact_ventes[order_id] )
              )
    )
RETURN COUNTROWS ( FILTER ( t, NOT ISBLANK ( [@a] ) && ABS ( ROUND ( [@p] - [@a], 2 ) ) > 0.01 ) )
```

- **Référence** : 98 665 commandes comparables ; **303** en écart (264 paiements > articles, 39 inférieurs) ; écart net **+2 870,39**. Sans `ROUND`, la mesure « calcul » donnerait 381 : c'est l'artefact flottant décrit en 0.3.
- **Validation** : SQL Q59.

---

## Tableau de synthèse (à copier dans le rapport)

| N° | Mesure(s) principale(s) | Grain | Valeur de référence |
| --- | --- | --- | --- |
| 35 | GMV ; GMV hors annulées | article | 13 591 643,70 ; 13 494 400,74 |
| 36 | GMV livré | article | 13 221 498,11 |
| 37 | Transport | article | 2 251 909,54 |
| 38 | Paiements | séquence | 16 008 872,12 |
| 39 | Nb commandes ; livrées ; avec article | commande | 99 441 ; 96 478 ; 98 666 |
| 40 | Nb articles | article | 112 650 |
| 41 | Panier moyen | commande | 137,75 |
| 42 | GMV MoM %, GMV YoY % | mois | mai 2018 : −0,0001 ; +0,9691 |
| 43 | GMV YTD ; glissant 12 mois | mois | juin 2018 : 5 635 712,25 ; août 2018 : 10 428 712,46 |
| 44 | Taux d'annulation | commande | 0,6285 % (625 commandes) |
| 45 | Clients uniques ; actifs 12 mois | personne | 96 096 ; 74 030 (fin août 2018) |
| 46 | Nouveaux ; récurrents | personne | mars 2018 : 6 965 ; 150 (total 7 115) |
| 47 | Taux de réachat ; fréquence | personne | 3,12 % (2 997) ; 1,0348 |
| 48 | Valeur historique moyenne par client | personne | 142,44 |
| 49 | Rétention cohorte | personne × mois | janv. 2018 : 7 025 ; mois +1 = 0,34 % |
| 50 | Délais approbation / préparation / transport | commande | SQL Q50 |
| 51 | Délai moyen, médian, P90 | commande | 12,559 ; 10,22 ; 23,10 jours |
| 52 | Taux à temps ; taux de retard | commande | 93,23 % ; 6,77 % (sur 96 470) |
| 53 | Retard moyen | commande | 10,62 jours |
| 54 | Ratio transport / produits | article | 16,57 % |
| 55 | Score moyen ; taux négatif | évaluation | 4,0888 ; 14,63 % |
| 56 | Taux de commandes évaluées | commande | 98,68 % (98 128) |
| 57 | Vendeurs actifs ; contribution top 10 | vendeur | 3 095 ; 13,15 % |
| 58 | Part du moyen ; mensualités moyennes | séquence | carte 78,34 % ; 2,854 (carte 3,507) |
| 59 | Écart paiements vs articles+transport | commande | +2 870,39 ; 303 commandes |

## Méthode de validation (identique pour les 25 KPI)

1. Exécuter la requête correspondante de `validation_partie6.sql` sur `clean_final`.
2. Afficher la mesure DAX dans une carte avec **le même contexte** (même mois, même État). Les requêtes mensuelles du bloc « Contrôle mensuel » du SQL servent à mars 2018.
3. Comparer ; tolérance d'affichage 0,01 pour les montants.
4. Consigner le résultat dans un tableau `KPI | valeur SQL | valeur DAX | écart | statut`.
