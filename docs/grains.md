# Q22 : Grains des faits

## Tableau des grains

| Fait | Grain : une ligne = | Clé naturelle (`clean_final`) | Lignes |
|---|---|---|---|
| `fact_ventes` | un article d'une commande | `order_id` + `order_item_id` | 112 650 |
| `fact_commandes` | une commande | `order_id` | 99 441 |
| `fact_paiements` | une séquence de paiement | `order_id` + `payment_sequential` | 103 877 |
| `fact_evaluations` | une évaluation | `review_id` | 98 410 |

## fact_ventes

| Mesure | Additivité |
|---|---|
| `price`, `freight_value`, `total_ligne`, `quantite` (= 1) | additives |

- Dimensions : date (achat, limite d'expédition), client, vendeur, produit, géographie (client, vendeur), statut.
- Dégénérées : `order_id`, `order_item_id`.
- Toutes les lignes sont gardées ; `canceled` et `unavailable` sont exclus du GMV par filtre sur le statut.

## fact_commandes

| Mesure | Additivité |
|---|---|
| `nb_commandes`, `nb_articles`, `gmv`, `transport`, `livree_a_temps` | additives |
| `delai_livraison_jours`, `retard_jours` | non additives (moyenne, médiane, percentile) |

- Dimensions : date (cinq rôles), client, géographie client, statut. Dégénérée : `order_id`.
- Drapeaux `dq_*` conservés.
- Les montants sont agrégés au grain commande **avant** la jointure (Partie 2, §11).
- Les 775 commandes sans article gardent `gmv`, `transport`, `nb_articles` à 0.
- Les délais valent NULL (jamais 0) pour une commande non livrée.
- Le total payé n'est pas dupliqué : il vit dans `fact_paiements`.

## fact_paiements

| Mesure / attribut | Additivité |
|---|---|
| `payment_value` | additive |
| `payment_installments` | non additif (attribut) |

- Dimensions : date d'achat, client, statut, moyen de paiement. Dégénérées : `order_id`, `payment_sequential`.
- Drapeaux : `dq_sequence_discontinue`, `dq_installments_corrigees`.

## fact_evaluations

| Mesure | Additivité |
|---|---|
| `nb_evaluations`, `est_negative` (note ≤ 2) | additives |
| `review_score`, `delai_reponse_heures` | non additives (on moyenne) |

- Dimensions : date (création, réponse), client, géographie client, statut. Dégénérées : `review_id`, `order_id`.
- Drapeaux : `is_latest_review_of_order`, `dq_avant_achat` (indicateur 55).

## Validation

| Contrôle | Attendu | Obtenu |
|---|---|---|
| Lignes = clés distinctes (4 faits) | 112650 / 99441 / 103877 / 98410 | identique |
| Lignes orphelines | 0 / 0 / 0 | 0 / 0 / 0 |
| GMV au grain commande | 13 591 643,70 | 13 591 643,70 |
| Transport au grain commande | 2 251 909,54 | 2 251 909,54 |
| Commandes sans article | 775 | 775 |
| Total des paiements | 16 008 872,12 | 16 008 872,12 |

## Limite connue : évaluations

L'audit de la Partie 2 comptait 98 673 commandes évaluées. Après R11 (un enregistrement par `review_id`, le plus récent), `clean_final.reviews` en compte 98 128. Environ **545 commandes (0,5 %) n'ont plus d'évaluation**. L'indicateur 55 porte sur les évaluations conservées ; aucune autre mesure n'est touchée.
