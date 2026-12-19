# Partie 8 : catalogue DAX (Customer Intelligence et fidélisation)

Table de mesures : `Mesures`. Dossier d'affichage conseillé : `Partie 8 - Customer`.
Les noms de tables et colonnes sont ceux de la Partie 6 (`fact_commandes`, `dim_client`, `dim_statut_commande`, `dim_date`).
La Partie 8 ne dépend pas de la Partie 7 : elle réutilise seulement les mesures des Parties 5 et 6 (`Clients uniques`, `Taille de cohorte`, `Rétention cohorte`, `GMV commandes`).

Constantes : date de référence = 1er septembre 2018 (clé `20180901`) ; fin d'observation des cohortes = août 2018 (index `24224` = 2018 × 12 + 8).

## 1. Q65 : variables RFM (colonnes calculées dans `dim_client`)

Commande valide = statut non exclu (`est_exclu_gmv = FALSE`, donc ni annulée ni indisponible), au moins un article, achetée avant le 1er septembre 2018.

```dax
rfm_dernier_achat_key =
CALCULATE (
    MAX ( fact_commandes[date_achat_key] ),
    dim_statut_commande[est_exclu_gmv] = FALSE (),
    fact_commandes[nb_articles] > 0,
    fact_commandes[date_achat_key] < 20180901
)

rfm_recence_j =
VAR k = dim_client[rfm_dernier_achat_key]
RETURN
    IF (
        NOT ISBLANK ( k ),
        DATE ( 2018, 9, 1 )
            - DATE ( INT ( k / 10000 ), MOD ( INT ( k / 100 ), 100 ), MOD ( k, 100 ) )
    )

rfm_frequence =
CALCULATE (
    [Nb commandes],
    dim_statut_commande[est_exclu_gmv] = FALSE (),
    fact_commandes[nb_articles] > 0,
    fact_commandes[date_achat_key] < 20180901
)

rfm_montant =
ROUND (
    CALCULATE (
        [GMV commandes],
        dim_statut_commande[est_exclu_gmv] = FALSE (),
        fact_commandes[nb_articles] > 0,
        fact_commandes[date_achat_key] < 20180901
    ),
    2
)
```

Les clients sans commande valide (1 113 personnes) ont des colonnes vides et restent hors RFM.

- **Validation** : SQL section Q65. Attendu : 94 983 personnes ; récence médiane 222 j ; montant moyen 142,07 BRL ; fréquence moyenne 1,0338.

## 2. Q66 : seuils, scores et segments

Les seuils sont calculés une seule fois dans une petite table (pas de `RANKX` ni de `NTILE`, qui départagent les ex aequo au hasard et coûtent O(n²)). `PERCENTILEX.INC` est l'équivalent exact de `percentile_cont`.

```dax
-- Table calculée
RFM seuils =
ROW (
    "r20", CONVERT ( PERCENTILE.INC ( dim_client[rfm_recence_j], 0.2 ), DOUBLE ),
    "r40", CONVERT ( PERCENTILE.INC ( dim_client[rfm_recence_j], 0.4 ), DOUBLE ),
    "r60", CONVERT ( PERCENTILE.INC ( dim_client[rfm_recence_j], 0.6 ), DOUBLE ),
    "r80", CONVERT ( PERCENTILE.INC ( dim_client[rfm_recence_j], 0.8 ), DOUBLE ),
    "m20", CONVERT ( PERCENTILE.INC ( dim_client[rfm_montant], 0.2 ), DOUBLE ),
    "m40", CONVERT ( PERCENTILE.INC ( dim_client[rfm_montant], 0.4 ), DOUBLE ),
    "m60", CONVERT ( PERCENTILE.INC ( dim_client[rfm_montant], 0.6 ), DOUBLE ),
    "m80", CONVERT ( PERCENTILE.INC ( dim_client[rfm_montant], 0.8 ), DOUBLE )
)
```

```dax
-- Colonnes calculées dans dim_client
score_r =
IF (
    NOT ISBLANK ( dim_client[rfm_recence_j] ),
    5 - (
        ( dim_client[rfm_recence_j] > MAX ( 'RFM seuils'[r20] ) )
      + ( dim_client[rfm_recence_j] > MAX ( 'RFM seuils'[r40] ) )
      + ( dim_client[rfm_recence_j] > MAX ( 'RFM seuils'[r60] ) )
      + ( dim_client[rfm_recence_j] > MAX ( 'RFM seuils'[r80] ) )
    )
)

score_f =
SWITCH ( TRUE (),
    ISBLANK ( dim_client[rfm_frequence] ), BLANK (),
    dim_client[rfm_frequence] = 1, 1,
    dim_client[rfm_frequence] = 2, 2,
    3 )

score_m =
IF (
    NOT ISBLANK ( dim_client[rfm_montant] ),
    1 + (
        ( dim_client[rfm_montant] > MAX ( 'RFM seuils'[m20] ) )
      + ( dim_client[rfm_montant] > MAX ( 'RFM seuils'[m40] ) )
      + ( dim_client[rfm_montant] > MAX ( 'RFM seuils'[m60] ) )
      + ( dim_client[rfm_montant] > MAX ( 'RFM seuils'[m80] ) )
    )
)

segment_rfm =
SWITCH ( TRUE (),
    ISBLANK ( dim_client[score_f] ),                        "0 Non évalué",
    dim_client[score_f] >= 2 && dim_client[score_r] >= 3,    "1 Fidèles actifs",
    dim_client[score_f] >= 2,                                "2 Fidèles endormis",
    dim_client[score_r] >= 4 && dim_client[score_m] >= 4,    "3 Nouveaux premium",
    dim_client[score_r] >= 4,                                "4 Nouveaux standard",
    dim_client[score_m] >= 4,                                "5 Gros paniers à réactiver",
    dim_client[score_r] >= 2,                                "6 Occasionnels",
    "7 Perdus" )
```

Si Power BI signale une dépendance circulaire entre `RFM seuils` et les scores, importer à la place la table `p8.rfm` du script SQL (mêmes valeurs, voir la validation).

- **Validation** : SQL section Q66. Les seuils doivent valoir R : 96, 180, 271, 386 ; M : 39,9, 69,9, 109,9, 179,9. Effectifs : 1 860 / 1 026 / 14 735 / 22 108 / 20 957 / 22 679 / 11 618.

## 3. Q67 : contribution des segments

Une commande est comptée dans le segment de sa personne : `dim_client[segment_rfm]` filtre `fact_commandes` par la relation existante.

```dax
Clients RFM =
CALCULATE ( DISTINCTCOUNT ( dim_client[client_key] ), NOT ISBLANK ( dim_client[rfm_frequence] ) )

GMV RFM =
CALCULATE (
    [GMV commandes],
    dim_statut_commande[est_exclu_gmv] = FALSE (),
    fact_commandes[nb_articles] > 0,
    fact_commandes[date_achat_key] < 20180901
)

Commandes RFM =
CALCULATE (
    [Nb commandes],
    dim_statut_commande[est_exclu_gmv] = FALSE (),
    fact_commandes[nb_articles] > 0,
    fact_commandes[date_achat_key] < 20180901
)

% clients segment =
DIVIDE ( [Clients RFM], CALCULATE ( [Clients RFM], REMOVEFILTERS ( dim_client[segment_rfm] ) ) )

% GMV segment =
DIVIDE ( [GMV RFM], CALCULATE ( [GMV RFM], REMOVEFILTERS ( dim_client[segment_rfm] ) ) )

Panier moyen RFM = DIVIDE ( [GMV RFM], [Commandes RFM] )

GMV par client RFM = DIVIDE ( [GMV RFM], [Clients RFM] )

Part GMV clients 2+ commandes =
DIVIDE (
    CALCULATE ( [GMV RFM], dim_client[score_f] >= 2 ),
    CALCULATE ( [GMV RFM], REMOVEFILTERS ( dim_client[segment_rfm] ) )
)
```

- **Validation** : SQL section Q67. GMV total 13 494 255,74 ; « Gros paniers à réactiver » 41,82 % du GMV pour 22,06 % des clients ; clients 2+ commandes 5,56 %.

## 4. Q68 et Q69 : cohortes

La matrice de la Q68 est la mesure `Rétention cohorte` de la Partie 6 (indicateur 49), sans modification : lignes = `mois_cohorte`, colonnes = `rang_mois`. Ajouts pour comparer les cohortes malgré l'observation incomplète.

```dax
-- Cohorte observable jusqu'au rang k ? (fin d'observation : août 2018 = 24224)
Cohorte observable =
VAR c = SELECTEDVALUE ( fact_commandes[mois_cohorte] )
VAR k = SELECTEDVALUE ( fact_commandes[rang_mois] )
RETURN INT ( c / 100 ) * 12 + MOD ( c, 100 ) + k <= 24224

-- Courbe moyenne pondérée : cohortes de 2017-01 à 2018-08 qui ont atteint le rang k
Base observable rang k =
VAR k = SELECTEDVALUE ( fact_commandes[rang_mois] )
RETURN
    SUMX (
        FILTER (
            VALUES ( fact_commandes[mois_cohorte] ),
            fact_commandes[mois_cohorte] >= 201701
                && INT ( fact_commandes[mois_cohorte] / 100 ) * 12
                   + MOD ( fact_commandes[mois_cohorte], 100 ) + k <= 24224
        ),
        [Taille de cohorte]
    )

Actifs rang k observable =
VAR k = SELECTEDVALUE ( fact_commandes[rang_mois] )
RETURN
    SUMX (
        FILTER (
            VALUES ( fact_commandes[mois_cohorte] ),
            fact_commandes[mois_cohorte] >= 201701
                && INT ( fact_commandes[mois_cohorte] / 100 ) * 12
                   + MOD ( fact_commandes[mois_cohorte], 100 ) + k <= 24224
        ),
        [Clients uniques]
    )

-- Rétention moyenne rang k : voir la définition juste après ce bloc

-- Rachat cumulé à 3 mois (au moins une commande aux rangs 1 à 3), par cohorte
Rachat cumulé 3 mois =
VAR c = SELECTEDVALUE ( fact_commandes[mois_cohorte] )
VAR observable = INT ( c / 100 ) * 12 + MOD ( c, 100 ) + 3 <= 24224
RETURN
    IF (
        observable && c >= 201701,
        DIVIDE (
            CALCULATE (
                DISTINCTCOUNT ( fact_commandes[client_key] ),
                fact_commandes[rang_mois] >= 1,
                fact_commandes[rang_mois] <= 3
            ),
            [Taille de cohorte]
        )
    )
```

Mesure finale de la courbe moyenne :

```dax
Rétention moyenne rang k =
VAR k = SELECTEDVALUE ( fact_commandes[rang_mois] )
RETURN IF ( k > 0, DIVIDE ( [Actifs rang k observable], [Base observable rang k] ) )
```

Une variante `Rachat cumulé 6 mois` s'obtient en remplaçant `3` par `6` (deux endroits) et `<= 3` par `<= 6`.

- **Validation** : SQL sections Q68 et Q69. Cohorte de janvier 2018 : 7 025 ; 24 (0,34 %) ; 27 (0,38 %). Courbe moyenne : rang 1 = 453 / 89 493 = 0,506 % ; rang 3 = 0,261 % ; rang 12 = 40 / 22 317 = 0,179 %. Rachat cumulé à 3 mois : 830 / 77 482 = 1,07 % sur les 17 cohortes de janvier 2017 à mai 2018.

## 5. Q70 : satisfaction initiale et réachat

Le calcul demande « première commande », « avis de cette commande » et « commandes suivantes après la création de l'avis », ce qui est lourd en DAX. On matérialise donc la table au grain personne en SQL (`p8.q70_eligible`, une ligne par personne) et on l'importe sous le nom `Satisfaction_rachat`, sans relation (table autonome).

```dax
-- Colonne calculée dans Satisfaction_rachat
groupe_note =
SWITCH ( TRUE (),
    Satisfaction_rachat[review_score] <= 2, "1 Négatif (1-2)",
    Satisfaction_rachat[review_score] = 3,  "2 Neutre (3)",
    "3 Positif (4-5)" )

Clients Q70 = COUNTROWS ( Satisfaction_rachat )

Racheteurs 180 j =
CALCULATE ( COUNTROWS ( Satisfaction_rachat ), Satisfaction_rachat[rachat_180j_apres_avis] = TRUE () )

Taux de réachat 180 j = DIVIDE ( [Racheteurs 180 j], [Clients Q70] )

Écart de réachat vs positifs (points) =
[Taux de réachat 180 j]
    - CALCULATE ( [Taux de réachat 180 j], Satisfaction_rachat[groupe_note] = "3 Positif (4-5)" )
```

- **Validation** : SQL section Q70 : 52 168 personnes éligibles ; négatif 88 / 6 356 = 1,385 % ; neutre 84 / 4 491 = 1,870 % ; positif 769 / 41 321 = 1,861 %. Les tests statistiques ne se font pas en DAX (voir `analyse_partie8.py`).
