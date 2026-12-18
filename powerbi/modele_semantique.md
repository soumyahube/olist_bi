# Partie 5 : Modèle sémantique Power BI (Q29 à Q34)

## Q29 — Connexion au Data Warehouse et justification du modèle

### Connexion à la source

- **SGBD** : PostgreSQL, serveur `localhost:5432`, base `olist_dw`, schéma `dw`.
- **Fournisseur** : Npgsql, installé depuis le lien proposé par Power BI Desktop à la première connexion.
- **Mode** : **Import**. Les 11 tables et environ 400 000 lignes tiennent largement en mémoire. Les mesures sont plus rapides qu'en DirectQuery et toutes les fonctions de Time Intelligence sont disponibles.

### Tables importées (11 tables)

- **4 tables de faits** : `fact_ventes`, `fact_commandes`, `fact_paiements`, `fact_evaluations`.
- **7 dimensions** : `dim_date`, `dim_client`, `dim_vendeur`, `dim_produit`, `dim_geographie`, `dim_statut_commande`, `dim_moyen_paiement`.

Tables exclues : les 8 vues `dim_date_*` (les rôles de dates passent par des relations inactives) et `dim_client_scd2` (utilisée uniquement pour Q25).

### Préparation dans Power Query et le modèle

- Renommage des tables pour supprimer le préfixe `dw ` : `fact_ventes`, `dim_date`, etc.
- Suppression de la ligne `date_key = -1` dans `dim_date` (sa date est vide et empêcherait le marquage comme table de dates). Les faits pointant vers −1 tombent dans la ligne « (Vide) » de la relation, comportement attendu.
- Marquage de `dim_date` comme **table de dates** sur `date_complete`.
- Tri de `libelle_mois` par `mois` et de `libelle_jour` par `jour_semaine`.
- Masquage de toutes les colonnes `*_key` dans les 4 faits.
- Création de la table vide `Mesures` pour héberger les mesures DAX.

### Relations et cardinalités

Toutes les relations sont **un à plusieurs (`1:*`)**, de la dimension vers le fait, en **filtrage unidirectionnel**. Le modèle est une constellation : les 4 faits ne sont pas reliés entre eux et partagent des dimensions conformes. Aucune relation bidirectionnelle.

- **`fact_ventes`** (8 relations) : `dim_client`, `dim_date` (date d'achat active, date limite d'expédition inactive), `dim_geographie` (client actif, vendeur inactif), `dim_produit`, `dim_statut_commande`, `dim_vendeur`.
- **`fact_commandes`** (8 relations) : `dim_client`, `dim_date` (achat actif ; approbation, transporteur, livraison, estimée inactives), `dim_geographie` (client), `dim_statut_commande`.
- **`fact_paiements`** (4 relations) : `dim_client`, `dim_date` (achat), `dim_moyen_paiement`, `dim_statut_commande`.
- **`fact_evaluations`** (5 relations) : `dim_client`, `dim_date` (création active, réponse inactive), `dim_geographie` (client), `dim_statut_commande`.

Total : **25 relations, dont 18 actives et 7 inactives**, en cohérence avec les 8, 8, 4 et 5 clés étrangères du DW.

---

## Q30 — Relations actives et inactives pour les rôles de dates

Power BI n'autorise qu'une seule relation active entre deux tables. Chaque fait conserve donc une seule date active (achat pour ventes/commandes/paiements, création pour évaluations). Les autres rôles temporels sont activés à la demande via `USERELATIONSHIP` dans les mesures DAX :

- `GMV par date limite d'expédition`
- `GMV par État vendeur` (géographie vendeur)
- `Commandes par date d'approbation`
- `Commandes par date de remise au transporteur`
- `Commandes par date de livraison`
- `Commandes par date estimée`
- `Évaluations par date de réponse`

Une seule table `dim_date` suffit : pas de copies à maintenir et un filtre de période unique s'applique à toute la page.

### Limites du modèle en constellation

`dim_produit` et `dim_vendeur` ne sont reliées qu'à `fact_ventes`. Filtrer par catégorie ou par vendeur n'a donc aucun effet sur `fact_paiements`, `fact_commandes` et `fact_evaluations`. Pour croiser un paiement ou une note avec un produit ou un vendeur, il faut passer par `order_id` (mesures avec `TREATAS`, Parties 7 à 10).

Les données couvrent **janvier 2017 à août 2018** : le YoY n'est calculable que de janvier à août 2018. Il faut le signaler dans le rapport et restreindre les visuels à cette période.

---

## Q31 — Organisation des mesures, variables, contexte de filtre et itérateurs

### Organisation

Les **40 mesures** sont stockées dans la table `Mesures` et réparties en 6 dossiers d'affichage : Base, Contexte, Dates, Time Intelligence, Classement, Scénarios.

### Mesures de base

`GMV`, `Transport`, `Paiements`, `Nb commandes`, `Nb articles`, `GMV commandes`, `Commandes avec article`, `GMV livré`, `Nb évaluations`, `Score moyen`.

`Panier moyen` utilise des variables :

```dax
Panier moyen =
VAR Gmv = [GMV commandes]
VAR Cmd = [Commandes avec article]
RETURN DIVIDE ( Gmv, Cmd )