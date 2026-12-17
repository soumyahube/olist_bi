# Règles métiers (staging -> clean_final)

| Règle | Table | Règle appliquée | Action |
|---|---|---|---|
| R00 | tables avec dates ou nombres | Valeur non convertible | Rejeter |
| R01 | toutes | Espaces autour supprimés, chaîne vide = NULL, types convertis | Corriger |
| R02 | geolocation, customers, sellers | Ville en minuscules, sans accents ni ponctuation parasite | Corriger |
| R03 | geolocation | Latitude de -34 à 6 et longitude de -74 à -34 | Rejeter |
| R04 | geolocation | Une ligne par préfixe : coordonnées médianes, ville et État les plus fréquents | Agréger |
| R05 | geolocation, customers, sellers | Code postal sur 5 chiffres, État en majuscules | Corriger |
| R06 | translation | Ajout de pc_gamer, portateis_cozinha_e_preparadores_de_alimentos, non_renseigne | Compléter |
| R07 | products | Catégorie absente = non_renseigne ; colonnes « lenght » renommées « length » | Corriger |
| R08 | payments | Type dans credit_card, boleto, voucher, debit_card et montant > 0 | Rejeter |
| R09 | payments | Mensualités < 1 ramenées à 1 (dq_installments_corrigees) | Corriger |
| R10 | payments | Numéros de séquence incomplets (dq_sequence_discontinue) | Signaler |
| R11 | reviews | Un seul enregistrement par review_id, le plus récent | Rejeter les anciens |
| R12 | reviews | Dernière évaluation de chaque commande (is_latest_review_of_order) | Marquer |
| R13 | reviews | Évaluation créée avant l'achat (dq_avant_achat) | Signaler |
| R14 | orders | Dates dans le désordre (dq_chronologie_incoherente) | Signaler |
| R15 | orders | Livrée sans date (dq_livree_sans_date) ou date sans statut livré (dq_date_sans_livraison) | Signaler |
| R16 | orders | Commande sans article (dq_sans_article) ; à exclure du GMV | Signaler |
| R17 | orders | Paiements différents de articles + transport de plus de 0,01 BRL (dq_ecart_paiement) | Signaler |

Les lignes rejetées (R00, R03, R08, R11) sont enregistrées dans `clean_final.rejets` avec la règle, le motif et la ligne d'origine.
