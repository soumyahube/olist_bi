# Q25 : dimensions dégénérées et SCD de types 1 et 2

## Dimensions dégénérées

Une dimension dégénérée est un identifiant qui reste dans le fait sans table de dimension, car il n'a aucun attribut à décrire. Le modèle en contient cinq : **`order_id`** et **`order_item_id`** dans `fact_ventes`, **`order_id`** dans `fact_commandes`, **`order_id`** et **`payment_sequential`** dans `fact_paiements`, **`review_id`** et **`order_id`** dans `fact_evaluations`. Chacune identifie la ligne du fait, donc elle porte son grain, et `order_id` relie les quatre faits entre eux.

Ce lien permet le **drill-across** : agréger chaque fait au grain commande, puis les joindre. C'est ainsi que l'indicateur 59 (paiements contre articles et transport) évite la double comptabilisation démontrée en Q28. Sur les 98 666 commandes qui ont des articles, toutes retrouvent leur ligne dans `fact_commandes`.

## SCD de type 1 : écraser

En type 1, un changement d'attribut remplace l'ancienne valeur, sans historique. `dim_client` fonctionne ainsi : elle garde l'adresse de la **dernière commande** de chaque personne. Pour le simuler, un `UPDATE` change l'adresse d'un client (maceio, AL) en « ville modifiée (simulation), ZZ », puis la restaure. Ses 2 commandes sont **2 sur 2** vues avec la nouvelle adresse, y compris la plus ancienne : le type 1 réécrit le passé.

La conséquence se mesure sur les vraies données : **272 commandes** sont décrites par `dim_client` avec une adresse différente de celle de leur achat.

## SCD de type 2 : versionner

Le type 2 ajoute une ligne à chaque changement et garde l'ancienne, avec sa période de validité. La table **`dw.dim_client_scd2`** est séparée de `dim_client`, pour ne pas toucher aux faits déjà chargés. Elle porte `date_debut`, `date_fin` (9999-12-31 pour la version courante) et `est_courant`, et reste reliée à `dim_client` par `client_key`.

L'historique est **reconstruit depuis les vraies commandes** : un client reçoit un nouvel `customer_id` à chaque commande, parfois avec une autre adresse (voir Q9). Une version est une suite de commandes consécutives d'une même personne à la même adresse. Les intervalles sont demi-ouverts (`date_debut` ≤ achat < `date_fin`), pour qu'aucun achat ne tombe dans deux versions ou dans aucune.

Résultat : **96 355 versions** pour 96 096 personnes, dont **252 personnes** ont changé d'adresse. Une commande retrouve la bonne adresse en joignant `fact_commandes.achat_ts` à l'intervalle : les 99 441 commandes retrouvent **exactement une version**, sans duplication (GMV inchangé à 13 591 643,70), et l'adresse retrouvée est identique à celle de l'achat dans les 99 441 cas.

## Limites

Seules **0,26 % des commandes** (272 sur 99 441) sont concernées : Olist contient peu de clients qui déménagent, et la plupart n'achètent qu'une fois. Le type 2 est ici une démonstration de méthode plus qu'un gain analytique. Les faits portent `client_key` (type 1) et non la clé de `dim_client_scd2` : retrouver l'adresse d'époque passe par la jointure sur `achat_ts`, pas par une clé directe. Un chargement qui stockerait la clé de version dans le fait serait la suite logique en production.

## Validation

| Contrôle | Résultat |
|---|---|
| Colonnes dégénérées présentes dans les faits | 7 sur 7 |
| Drill-across `fact_ventes` vers `fact_commandes` | 98 666 = 98 666 |
| SCD1 : adresse avant, puis après, puis restauration | maceio / AL, écrasée, restaurée |
| SCD1 : commandes vues avec la nouvelle adresse | 2 sur 2 |
| SCD2 : personnes, versions, personnes à plusieurs versions | 96 096 ; 96 355 ; 252 |
| SCD2 : une seule version courante par personne | 96 096 = 96 096 |
| SCD2 : versions qui se chevauchent | 0 |
| SCD2 : commandes avec exactement une version, GMV | 99 441 ; 13 591 643,70 |
| SCD2 : adresse de la version différente de celle de la commande | 0 |
| Type 1 seul : commandes avec une adresse différente de l'achat | 272 |
