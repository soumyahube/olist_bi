# Partie 5 : modèle sémantique Power BI (Q29 et Q30)

## Connexion (Q29)

Source : **PostgreSQL**, serveur `localhost:5432`, base `olist_dw`, schéma `dw`. Power BI Desktop demande le fournisseur **Npgsql** à la première connexion ; il s'installe depuis le lien proposé. Mode **Import** : 12 tables et environ 400 000 lignes tiennent largement en mémoire, les mesures sont plus rapides qu'en DirectQuery, et les fonctions de Time Intelligence sont toutes disponibles.

Tables à importer : les 4 faits (`fact_ventes`, `fact_commandes`, `fact_paiements`, `fact_evaluations`) et les 7 dimensions (`dim_date`, `dim_client`, `dim_vendeur`, `dim_produit`, `dim_geographie`, `dim_statut_commande`, `dim_moyen_paiement`). Ne pas importer les 8 vues `dim_date_*` : les rôles de dates passent par des relations inactives. `dim_client_scd2` reste hors du modèle (elle sert à Q25).

Préparation dans Power Query : dans `dim_date`, **supprimer la ligne `date_key = -1`** (sa date est vide, ce qui empêche de marquer la table comme table de dates). Les faits qui pointent vers −1 (commandes non livrées, par exemple) tombent alors dans la ligne « (Vide) » de la relation, comportement attendu. Les autres dimensions gardent leur membre « inconnu ».

Dans le modèle : marquer `dim_date` comme **table de dates** sur `date_complete`, trier `libelle_mois` par `mois` et `libelle_jour` par `jour_semaine`, masquer toutes les colonnes de clés dans les faits, et créer une table vide `Mesures` (Entrer des données) pour héberger les mesures.

## Relations et cardinalités

Toutes les relations sont **un à plusieurs**, de la dimension vers le fait, en **filtrage unidirectionnel** (la dimension filtre le fait). C'est un schéma en constellation : les quatre faits ne sont pas reliés entre eux, ils partagent des dimensions conformes. Aucune relation bidirectionnelle : elle créerait des chemins ambigus entre les faits et ralentirait les mesures sans rien apporter ici.

**`fact_ventes`** : `dim_date[date_key]` vers `date_achat_key` (active) et vers `date_limite_exped_key` (inactive) ; `dim_client` vers `client_key` ; `dim_vendeur` vers `vendeur_key` ; `dim_produit` vers `produit_key` ; `dim_geographie[geographie_key]` vers `geographie_client_key` (active) et vers `geographie_vendeur_key` (inactive) ; `dim_statut_commande` vers `statut_key`.

**`fact_commandes`** : `dim_date` vers `date_achat_key` (active) et vers `date_approbation_key`, `date_transporteur_key`, `date_livraison_key`, `date_estimee_key` (inactives) ; `dim_client` ; `dim_geographie` vers `geographie_client_key` ; `dim_statut_commande`.

**`fact_paiements`** : `dim_date` vers `date_achat_key` ; `dim_client` ; `dim_statut_commande` ; `dim_moyen_paiement`.

**`fact_evaluations`** : `dim_date` vers `date_creation_key` (active) et vers `date_reponse_key` (inactive) ; `dim_client` ; `dim_geographie` vers `geographie_client_key` ; `dim_statut_commande`.

Cela fait **25 relations dont 18 actives et 7 inactives**, ce qui correspond aux 8, 8, 4 et 5 clés étrangères du DW.

## Rôles de dates : actives et inactives (Q30)

Power BI n'autorise qu'une relation active entre deux tables. Chaque fait garde donc une seule date **active**, celle de l'achat (ou de la création pour les évaluations), et les autres rôles passent par `USERELATIONSHIP` dans une mesure. Une seule table de dates suffit : pas de copies à maintenir, et un filtre de période unique sur la page. Même logique pour `dim_geographie` dans `fact_ventes` : le client est actif, le vendeur est activé à la demande.

## Limites à connaître

Comme `dim_produit` et `dim_vendeur` ne sont reliées qu'à `fact_ventes`, filtrer par catégorie ou par vendeur **n'a aucun effet** sur `fact_paiements`, `fact_commandes` et `fact_evaluations`. Pour croiser un paiement ou une note avec un produit ou un vendeur, il faut passer par `order_id` (mesures avec `TREATAS`, Parties 7 à 10), exactement comme le drill-across de Q28. Autre limite : les données n'ont des mois exploitables que de **janvier 2017 à août 2018** (voir `dim_date.md`), donc le YoY n'existe que de janvier à août 2018. Il faut le signaler dans le rapport et restreindre les visuels à cette période.
