# Q26 à Q28 : implémentation physique, chargement et intégrité du Data Warehouse

## Choix de PostgreSQL (Q26)

Le Data Warehouse est implémenté dans **PostgreSQL 16**, déjà utilisé pour le staging, `clean_final` et le journal `ctl`. Un seul moteur évite toute migration entre la Partie 3 et la Partie 4. Il est gratuit, tourne dans un conteneur Docker reproductible (`docker-compose.yml`), et offre ce dont le pipeline a besoin : `ON CONFLICT` pour les chargements rejouables, fonctions de fenêtre pour l'historique SCD, `percentile_cont` pour les délais médians. **Power BI** s'y connecte avec son connecteur PostgreSQL natif, ce qui prépare la Partie 5. SQL Server aurait demandé une installation Windows et une licence pour un gain nul sur ce volume.

## Objets créés

Le schéma **`dw`** contient 12 tables : 7 dimensions (`dim_date`, `dim_client`, `dim_vendeur`, `dim_produit`, `dim_geographie`, `dim_statut_commande`, `dim_moyen_paiement`), 4 faits (`fact_ventes`, `fact_commandes`, `fact_paiements`, `fact_evaluations`) et `dim_client_scd2` (Q25). Chaque dimension porte une **clé de substitution** auto-générée et un membre inconnu de clé −1. Huit **vues** matérialisent les rôles de `dim_date`.

Les faits portent une clé primaire sur leur grain et 25 clés étrangères au total (8, 8, 4 et 5). **26 index** couvrent ces clés étrangères, et un `ANALYZE` suit chaque chargement. Les index n'accélèrent pas les 100 000 lignes d'aujourd'hui de façon spectaculaire, mais ils sont la base des filtres et jointures que Power BI enverra à partir de la Partie 5.

*[Capture à insérer : schéma `dw` et diagramme entité-relation dans DBeaver.]*

## Chargement (Q27)

`etl/charger_dw.py` exécute dans l'ordre les scripts de `sql/03_dw`, chacun dans une transaction, et journalise une ligne par script, une par table (lignes source et cible) et un total dans `ctl.journal`. Les faits sont rechargés par **TRUNCATE puis INSERT** : une ligne disparue de `clean_final` ne survit donc pas dans le DW. Chaque fait part de `clean_final`, cherche ses clés de substitution, et pointe vers −1 si la clé ou la date est absente. Dans `fact_commandes`, les articles sont **agrégés avant la jointure** pour ne pas dupliquer les montants.

Le **rejeu complet** (`--reinitialiser` supprime le schéma `dw` puis tout reconstruit) donne les mêmes volumes que le premier chargement : 112 650 ventes, 99 441 commandes, 103 877 paiements et 98 410 évaluations.

## Intégrité et double comptabilisation (Q28)

Le script `06_validation.sql`, lancé par `etl/valider_dw.py`, vérifie la structure, les clés, les volumes et les montants. Les résultats sont dans `resultats/validation_dw.csv`.

Les **clés primaires** sont uniques dans les quatre faits, avec **zéro ligne orpheline** et zéro client inconnu. Les 279 commandes à géographie inconnue (−1) correspondent exactement aux commandes dont le préfixe postal est absent de `geolocation` : c'est une limite des données, pas une erreur de jointure. Les 2 965 commandes sans date de livraison ont à la fois `date_livraison_key = −1` et un délai NULL, jamais 0.

Les **montants** concordent avec la Partie 3 : GMV de 13 591 643,70 dans `fact_ventes` comme dans `fact_commandes`, transport de 2 251 909,54, paiements de 16 008 872,12, et les 775 commandes sans article conservées avec des mesures à 0. Joindre chaque fait à toutes ses dimensions ne change ni le nombre de lignes ni les sommes, car chaque dimension est unique sur sa clé.

La **démonstration de double comptabilisation** reprend le principe du Q11. Une jointure naïve de `fact_ventes` et `fact_paiements` sur `order_id` répète chaque article autant de fois qu'il y a de séquences de paiement, et chaque paiement autant de fois qu'il y a d'articles. Le GMV passe de 13 591 643,70 à **14 208 119,92** (+4,5 %), et le total des paiements de 16 008 872,12 à **20 308 134,71** (+26,9 %). La bonne méthode agrège chaque fait au grain commande puis joint les deux (`FULL JOIN`) : elle redonne les totaux exacts, et l'écart paiements moins (articles + transport) de **165 318,88** retombe sur le pont de la Partie 3 (`reconciliation_pont.csv`). C'est le principe du drill-across par `order_id`, dimension dégénérée commune aux faits.

## Validation

Les 27 contrôles de Q26 et Q28 sont réussis. L'exécution de `valider_dw.py` ajoute les contrôles de Q25 (dimensions dégénérées et SCD), documentés dans `dimensions_degenerees_scd.md`.
