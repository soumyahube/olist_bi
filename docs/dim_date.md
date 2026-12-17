# Q24 : Dimension Date et rôles temporels

## Plage

2016-01-01 à 2020-12-31, soit 1 827 jours. Les achats s'arrêtent au 17/10/2018 et les dates estimées au 12/11/2018, mais `shipping_limit_date` atteint le 09/04/2020 : couvrir jusqu'en 2020 évite de traiter ces dates comme aberrantes.

## Colonnes

`date_key` (AAAAMMJJ), `date_complete`, année, trimestre, mois (numéro, libellé), année-mois, semaine ISO, jour de la semaine (numéro, libellé), `est_weekend`, `est_ferie`, `est_periode_complete`. Le membre -1 (date inconnue) existe depuis Q23.

Jours fériés : fériés nationaux fixes brésiliens, plus Carnaval, Vendredi saint et Corpus Christi (calculés depuis la date de Pâques de chaque année).

## Période complète

Un mois est complet s'il est entièrement compris entre la première et la dernière date d'achat de `clean_final.orders`. Septembre 2016 et octobre 2018 sont incomplets.

## Rôles temporels

Une seule table physique `dw.dim_date`, une vue par rôle, une clé par rôle dans chaque fait.

| Fait | Clé | Vue de rôle |
|---|---|---|
| `fact_commandes` | `date_achat_key` | `dim_date_achat` |
| `fact_commandes` | `date_approbation_key` | `dim_date_approbation` |
| `fact_commandes` | `date_transporteur_key` | `dim_date_transporteur` |
| `fact_commandes` | `date_livraison_key` | `dim_date_livraison` |
| `fact_commandes` | `date_estimee_key` | `dim_date_estimee` |
| `fact_ventes` | `date_achat_key`, `date_limite_exped_key` | `dim_date_achat`, `dim_date_limite_expedition` |
| `fact_evaluations` | `date_creation_key`, `date_reponse_key` | `dim_date_creation_eval`, `dim_date_reponse_eval` |
| `fact_paiements` | `date_achat_key` | `dim_date_achat` |

Règle de chargement : `coalesce(to_char(la_date, 'YYYYMMDD')::int, -1)`. Une date NULL pointe vers -1.

## Heures

L'horodatage complet est conservé dans les faits (`achat_ts`, `livraison_ts`, `estimee_ts`). Pas de `dim_heure` : aucune analyse horaire n'est demandée.

## Validation

| Contrôle | Résultat |
|---|---|
| Script exécuté deux fois | `INSERT 0 1827` deux fois, sans erreur |
| Jours / attendus / clés distinctes | 1827 / 1827 / 1827 |
| Dates des données absentes de `dim_date` | 0 |
| Rôles de `orders` | 99441 chacun |
| Limite d'expédition | 112650 |
| Création et réponse des évaluations | 98410 chacun |
| GMV via `dim_date` | 13 591 643,70 |
| Mois incomplets | 2016-09 et 2018-10 à `false` |

## Limites pour l'indicateur 42 (MoM / YoY)

| Mois | GMV (BRL) | Remarque |
|---|---|---|
| 2016-09 | 267,36 | incomplet |
| 2016-11 | absent | aucune vente |
| 2016-12 | 10,90 | marqué complet mais inexploitable (une commande) |
| 2018-09 | 145,00 | marqué complet mais quasi vide (fin de l'extraction) |
| 2018-10 | absent | incomplet |

`est_periode_complete` ne suffit pas. La mesure Power BI compare des mois **de janvier 2017 à août 2018**. Le YoY n'est calculable que de janvier à août 2018. Une colonne `est_periode_exploitable` pourra être ajoutée plus tard.
