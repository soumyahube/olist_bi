# Olist BI : Sécurité et optimisation

**Projet n° 2 : Business Intelligence avancée**
Partie 12 : questions 87 à 90
Réalisé par le binôme : EL Mettichi Ilhame, Laaouina Soumya
Encadré par Pr. Amar AMAKSSOUM, année universitaire 2026-2027

## Introduction

Cette partie sécurise le modèle sémantique Power BI par une sécurité au niveau des lignes (RLS) dynamique par État, puis mesure et optimise ses performances. Elle porte sur le fichier `olist_bi_part12.pbix`, connecté au Data Warehouse (schéma `dw`). Elle ne dépend pas des analyses Python des Parties 10 et 11 : leurs résultats seront intégrés à la Partie 13.

**Preuves conservées** : `sql/03_dw/dim_securite.sql`, `perf/perf_avant.json`, `perf/perf_apres.json`, `perf/modele_avant.vpax`, `perf/modele_apres.vpax`, captures de la RLS (4 profils) et de DAX Studio.

## Q87. RLS dynamique par État

**Principe.** Une table de sécurité `dw.dim_securite` (utilisateur, État) est chargée dans le modèle **sans aucune relation** et masquée. Le rôle `RLS_Etat` filtre `dim_client[etat]` sur les États associés à `USERPRINCIPALNAME()`. Le filtre se propage de `dim_client` vers `fact_ventes`, `fact_commandes`, `fact_paiements` et `fact_evaluations`.

**Création de la table.** Le script `dim_securite.sql` est versionné avec les scripts du Data Warehouse. Il est idempotent : `CREATE ... IF NOT EXISTS`, `TRUNCATE`, puis `INSERT`. Il se termine par un contrôle (0 ligne attendue) qui vérifie que chaque État de la table existe dans `dim_client`.

```dax
-- Rôle RLS_Etat, sur la table dim_client
[etat] IN
    SELECTCOLUMNS(
        FILTER('dw dim_securite', 'dw dim_securite'[user_email] = USERPRINCIPALNAME()),
        "state", 'dw dim_securite'[state_code]
    )
```

Un second rôle, `admin`, est créé sans filtre pour les administrateurs du modèle.

**Choix de l'État.** Le filtre porte sur l'**État du client**. Dans `dim_client`, chaque client est classé dans l'État de sa dernière commande (SCD de type 1). Un client qui aurait changé d'État voit donc ses anciennes ventes rattachées à son État actuel.

**Tests des profils** (Power BI Desktop, « Voir comme » > Autre utilisateur > `RLS_Etat`). Chaque valeur affichée est comparée à une requête SQL indépendante sur `dw.fact_ventes` joint à `dw.dim_client`.

| Profil | États autorisés | GMV Power BI | GMV SQL | Résultat |
|---|---|---|---|---|
| resp.sp@olist.test | SP | 5 205 024,43 | 5 205 024,43 | Conforme |
| direction.generale@olist.test | SP, RJ, MG | 8 614 046,92 | 5 205 024,43 + 3 409 022,49 = 8 614 046,92 | Conforme |
| resp.nord@olist.test | PA, AM | 201 304,65 | 201 304,65 | Conforme |
| autre@test.com | aucun | vide | 0 | Conforme |

Le GMV sans RLS est de 13 591 643,70. Les quatre mesures testées (GMV, clients uniques, commandes livrées, tableau par État) se restreignent toutes, ce qui confirme la propagation du filtre aux faits.

**Réponse :** la sécurité est dynamique et fermée par défaut : un utilisateur absent de `dim_securite` ne voit aucune donnée. Les montants restent identiques à la source, la RLS ne fait que restreindre.

**Limites.**
- `dim_securite` est une table de configuration, pas une dimension : pas de clé de substitution, aucune relation.
- Dans Power BI Desktop, la RLS est testée par simulation. En production, il faut affecter les utilisateurs au rôle dans le service Power BI (Sécurité du jeu de données).
- Les tables des Parties 10 et 11 (score vendeurs, prévisions) ne sont pas encore dans le modèle. À leur ajout, il faudra décider si elles sont filtrées (score par État du vendeur) ou visibles par tous (prévisions globales).

## Q88. Analyse des performances

**Méthode.** Page de test `Test_Perf` avec cinq visuels sans chevauchement : courbe GMV par mois, matrice (mois), carte du délai médian, carte du P90 et tableau du top 10 vendeurs. Les mesures sont faites avec « Voir comme » arrêté. Deux outils :
- **Performance Analyzer** : 4 passages « avant » et 4 passages « après », avec export JSON ;
- **DAX Studio** (Server Timings, avec cache vidé à chaque exécution) : durées totales, Formula Engine (FE) et Storage Engine (SE).

**Performance Analyzer : durée totale par visuel (ms), 4 passages « avant ».**

| Visuel | P1 | P2 | P3 | P4 | Moyenne |
|---|---|---|---|---|---|
| GMV par mois | 268 | 193 | 218 | 87 | 191,5 |
| Matrice | 269 | 209 | 361 | 185 | 256,0 |
| Tableau top 10 | 142 | 258 | 217 | 188 | 201,3 |
| Cartes (médiane et P90, moyenne des deux) | 214,5 | 230 | 312,5 | 162 | 229,8 |

Le détail du premier passage montre que la durée du moteur DAX est très faible (6 à 48 ms) et que la ligne « Autre » (attente entre visuels chargés en parallèle) domine. Seule la ligne « Requête DAX » mesure les mesures elles-mêmes.

**Durée du moteur par visuel (export JSON, ms).**

| Visuel | Avant | Après |
|---|---|---|
| GMV par mois | 3 | 10 |
| Matrice | 3 | 4 |
| Tableau top 10 | 7 | 6 |
| Délai médian | 20 | 27 |
| Délai P90 | 17 | 23 |

**DAX Studio (Server Timings).**

| Mesure | Total | FE | SE | Requêtes SE | Lignes scannées |
|---|---|---|---|---|---|
| Médiane, avant | 49 ms | 31 | 18 | 1 | 96 478 |
| P90, avant | 31 ms | 21 | 10 | 1 | 96 478 |
| Médiane, après | 31 ms | 21 | 10 | 1 | 96 478 |
| P90, après | 30 ms | 17 | 13 | 1 | 96 478 |

**Réponse :** les temps de calcul sont déjà très courts. Les mesures les plus coûteuses sont la **médiane** et le **P90** de livraison (17 à 48 ms), car un percentile se calcule dans le Formula Engine sur les 96 478 commandes livrées. Ce sont des cibles légitimes, mais sans enjeu de performance réel à ce volume.

**Limites.** Chaque valeur DAX Studio vient d'un seul passage. Le premier passage est souvent à froid. La page « après » contient un visuel de plus (carte GMV) que la page « avant ».

## Q89. Colonnes à forte cardinalité et optimisation

**Diagnostic.** VertiPaq Analyzer (DAX Studio) donne un modèle de **88,02 MiB**, 28 tables et 210 colonnes. Les colonnes les plus lourdes sont des identifiants hash ou des horodatages à la seconde.

| Colonne | Cardinalité | Taille | Constat |
|---|---|---|---|
| `fact_commandes.achat_ts` | 98 875 | 6,06 Mo | horodatage à la seconde |
| `fact_paiements.order_id` | 99 437 | 5,58 Mo | hash de 32 caractères |
| `fact_ventes.order_id` | 98 666 | 5,58 Mo | hash |
| `fact_commandes.order_id` | 99 441 | 5,57 Mo | hash |
| `fact_evaluations.review_id` | 98 410 | 5,53 Mo | hash |
| `fact_evaluations.order_id` | 98 128 | 5,52 Mo | hash |
| `dim_client.customer_unique_id` | 96 097 | 5,46 Mo | hash |
| `fact_commandes.livraison_ts` | 95 665 | 4,00 Mo | horodatage à la seconde |

**Vérification des dépendances.** Avant toute suppression, les mesures, colonnes calculées, relations et rôles du modèle (fichier `.vpax`) ont été analysés. Les dates passent par `dim_date` via les clés `*_key`. Les horodatages n'étaient reliés qu'aux tables de dates générées automatiquement.

**Actions et décisions.**

| Action | Détail | Décision |
|---|---|---|
| Désactiver « Date/heure automatique » | supprime 8 tables cachées (`LocalDateTable` ×7 et le gabarit) | Appliquée |
| Supprimer `achat_ts`, `livraison_ts`, `estimee_ts` | ~14 Mo, remplacés par `dim_date` | Appliquée |
| Supprimer `review_id` | 5,5 Mo, aucune mesure | Appliquée |
| Supprimer `customer_unique_id` | 5,5 Mo, l'identité est portée par `client_key`, la valeur reste dans le DW | Appliquée |
| Supprimer `product_id`, `code_postal` (×2), `total_ligne`, `delai_reponse_heures`, `transport` | ~4 Mo, aucune référence | Appliquée |
| Conserver `order_id` (4 faits) | 22 Mo, utilisé par les mesures `Nb commandes évaluées`, `Écart paiements vs articles+transport`, `Écart %`, `Nb commandes en écart` | **Conservé, limite documentée** |
| Conserver `latitude` et `longitude` | utiles à une carte en Partie 13 | Conservé |

**Mesures coûteuses.** Les mesures de médiane et de P90 sont déjà écrites avec `CALCULATE` et un filtre sur colonne, sur la colonne précalculée `delai_livraison_jours`. Aucune réécriture n'est justifiée par les mesures. Les suppressions ne touchent aucune mesure.

**Réponse :** l'optimisation vise la mémoire, pas la vitesse : les colonnes à forte cardinalité sont des identifiants et des horodatages que les mesures n'utilisent pas.

**Limites et pistes.** Les `order_id` pèsent encore environ 22 Mo. Les remplacer par un `order_key` entier créé dans le DW, puis réécrire les 4 mesures de réconciliation, serait le principal gain restant. La table `Satisfaction_rachat` garde `client`, `order_id`, `ts_achat` et `ts_livraison` (~12 Mo) : à retirer si aucune mesure de la Partie 8 ne les utilise.

## Q90. Comparaison avant / après et stratégie d'actualisation

**Comparaison.**

| Indicateur | Avant | Après | Écart |
|---|---|---|---|
| Taille du modèle en mémoire | 88,02 MiB | **62,72 MiB** | **−25,30 MiB (−28,7 %)** |
| Tables | 28 | 20 | −8 |
| Colonnes | 210 | 143 | −67 |
| Médiane, total DAX Studio | 49 ms | 31 ms | −18 ms |
| P90, total DAX Studio | 31 ms | 30 ms | −1 ms |
| Médiane, moteur (Analyzer) | 20 ms | 27 ms | +7 ms |
| P90, moteur (Analyzer) | 17 ms | 23 ms | +6 ms |

**Performance Analyzer, durée totale moyenne par visuel (ms).**

| Visuel | Avant (4 passages) | Après (4 passages) |
|---|---|---|
| GMV par mois | 191,5 | 218,5 |
| Matrice | 256,0 | 241,3 |
| Tableau top 10 | 201,3 | 225,8 |
| Carte médiane | n.d. | 227,5 |
| Carte P90 | n.d. | 227,3 |
| Cartes (moyenne des deux) | 229,8 | 227,4 |

**Réponse :** le gain est net et mesuré sur la **mémoire** (−28,7 %). Il n'est **pas démontré sur les temps de requête** : les écarts vont dans les deux sens (−18 ms, +7 ms) et sont du même ordre que la variation d'un passage à l'autre (106 à 347 ms pour un même visuel). Les requêtes étaient déjà de l'ordre de 30 ms, il n'y avait pas de marge à gagner. L'intérêt de l'optimisation est un modèle plus léger, donc une actualisation et un chargement plus rapides.

**Limites.** Un seul passage par mesure DAX Studio, quatre passages Performance Analyzer, page « après » avec un visuel supplémentaire. Une comparaison plus fine demanderait au moins trois passages à froid par mesure.

### Stratégie d'actualisation

| Élément | Choix |
|---|---|
| Ordre de la chaîne | CSV sources, ETL Python (schéma `clean_final`), Data Warehouse PostgreSQL (`dw`, dont `dim_securite`), scripts d'analyse des Parties 10 et 11 (CSV), actualisation Power BI |
| Mode | Import, comme défini en Partie 1 |
| Fréquence | quotidienne, la nuit, après la fin de l'ETL ; actualisation manuelle possible après correction de données |
| Actualisation incrémentale | paramètres `RangeStart` et `RangeEnd` (type Date/Heure) filtrant la date d'achat de `fact_ventes` et `fact_commandes` ; par exemple 2 ans archivés et 1 mois actualisé. Fonction exécutée seulement dans le service Power BI : **documentée, non testée** ici |
| Passerelle | une passerelle de données locale (*On-premises data gateway*) est nécessaire pour atteindre PostgreSQL depuis le service |
| Sécurité | `dim_securite` est rechargée par son script idempotent ; les utilisateurs sont affectés au rôle `RLS_Etat` dans le service |
| Contrôles après chaque actualisation | GMV total = 13 591 643,70 ; nombre de lignes des faits ; médiane 10,22 j ; P90 23,10 j ; alerte si une valeur diverge |
| Suivi | journal de l'ETL (volumes, erreurs, durées) et historique d'actualisation du service |

## Validation

| Contrôle | Attendu | Obtenu |
|---|---|---|
| GMV par profil RLS = SQL | égal | égal (3 profils, 4e vide) |
| `dim_securite` : États inexistants dans `dim_client` | 0 ligne | 0 ligne |
| Rôles conservés après optimisation | `RLS_Etat`, `admin` | présents dans `modele_apres.vpax` |
| Colonnes supprimées absentes du modèle | absentes | absentes (`fact_commandes` vérifiée) |
| GMV total après optimisation | 13 591 643,70 | **à confirmer** |
| Pages du rapport sans erreur de champ | aucune erreur | **à confirmer** |

## Conclusion

La RLS dynamique par État fonctionne et donne les mêmes montants que le Data Warehouse. Le modèle est passé de 88,02 à 62,72 MiB sans modifier les mesures, en supprimant les colonnes inutilisées à forte cardinalité et les tables de dates automatiques. Les temps de requête, déjà très courts, ne changent pas de façon mesurable. Le principal gain restant est de remplacer les `order_id` par une clé entière.

## Annexe : fichiers

- `sql/03_dw/dim_securite.sql` : table de sécurité (exécution : `docker exec olist_pg psql -U postgres -d olist_dw -v ON_ERROR_STOP=1 -f /tmp/03_dw/dim_securite.sql`)
- `perf/perf_avant.json`, `perf/perf_apres.json` : exports Performance Analyzer
- `perf/modele_avant.vpax`, `perf/modele_apres.vpax` : exports VertiPaq Analyzer
