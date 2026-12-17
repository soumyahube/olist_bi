# Q21 : Processus décisionnels et matrice Bus de Kimball

## Processus décisionnels

| Processus | Décision à éclairer | Indicateurs | Fait associé |
|---|---|---|---|
| Vente | Quels produits, vendeurs et périodes portent le chiffre d'affaires ? Où le transport pèse-t-il trop ? | 35, 42, 54, 57 | `fact_ventes` |
| Commande et logistique | Les commandes sont-elles livrées à temps ? Combien sont annulées ? Les clients reviennent-ils ? | 41, 44, 47, 51, 52 | `fact_commandes` |
| Paiement | Les montants encaissés correspondent-ils aux articles ? Quels moyens de paiement sont utilisés ? | 59 | `fact_paiements` |
| Évaluation | Les clients sont-ils satisfaits, et où cela se dégrade-t-il ? | 55 | `fact_evaluations` |
| Gouvernance du pipeline | Les chargements sont-ils fiables (volumes, rejets, écarts) ? | G1, G2, G3 | schéma de gouvernance (hors matrice métier) |

## Matrice Bus

| Processus (fait) | Grain | Date (rôles) | Client | Vendeur | Produit | Géographie | Statut commande | Moyen paiement | Indicateurs servis |
|---|---|---|---|---|---|---|---|---|---|
| `fact_ventes` | un article | X (achat, limite d'expédition) | X | X | X | X (client, vendeur) | X | | 35, 42, 54, 57 |
| `fact_commandes` | une commande | X (achat, approbation, remise transporteur, livraison, estimée) | X | | | X (client) | X | | 41, 44, 47, 51, 52 |
| `fact_paiements` | une séquence de paiement | X (achat de la commande) | X | | | | X | X | 59 |
| `fact_evaluations` | une évaluation | X (création, réponse) | X | | | X (client) | X | | 55 |

## Justification des choix

- **Dimensions conformes** : `dim_date`, `dim_client`, `dim_geographie` et `dim_statut_commande` sont partagées par plusieurs faits. Elles permettent de rapprocher les processus.
- **Dimensions à fait unique** : `dim_vendeur` et `dim_produit` n'existent qu'au niveau de l'article ; `dim_moyen_paiement` qu'au niveau de la séquence de paiement.
- **Pas de vendeur dans `fact_commandes` ni `fact_evaluations`** : 1 278 commandes ont plusieurs vendeurs. Une note par vendeur passe par `order_id` vers `fact_ventes`.
- **`dim_moyen_paiement` sur `fact_paiements`** : 2 246 commandes mélangent plusieurs moyens de paiement.
- **Indicateur 59** : il croise `fact_ventes` et `fact_paiements`. `order_id` (dimension dégénérée) permet d'agréger chaque fait séparément, puis de joindre au grain commande (drill-across).
- **Indicateur 41** : servi par `fact_commandes`, qui porte le GMV agrégé par commande.
- **775 commandes sans article** : conservées dans `fact_commandes`, nécessaires au dénominateur de l'indicateur 44.
- **Gouvernance** : traitée à part (`ctl.file_ingestion`, `ctl.journal`, `clean_final.rejets`) ; elle ne partage que `dim_date` avec la matrice.

## Validation

| Contrôle | Résultat |
|---|---|
| Commandes ayant plusieurs vendeurs | 1278 |
| Commandes ayant plusieurs moyens de paiement | 2246 |
| Indicateurs 35, 41, 42, 44, 47, 51, 52, 54, 55, 57, 59 servis | 11 sur 11 |
