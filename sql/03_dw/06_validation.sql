-- Q26 / Q28 - Contrôles du Data Warehouse : structure, intégrité, volumes, montants, double comptabilisation.
-- Une seule requête, une ligne par contrôle : (test, verification, observe, resultat). Lecture seule.

WITH
-- Démonstration Q28 : jointure naïve ventes x paiements (un article se répète pour chaque séquence de paiement)
naif AS (
    SELECT sum(v.price) AS articles, sum(p.payment_value) AS paiements
    FROM dw.fact_ventes v
    LEFT JOIN dw.fact_paiements p ON p.order_id = v.order_id
),
-- Bonne méthode : chaque fait est agrégé au grain commande, puis les deux sont joints (FULL JOIN : rien n'est perdu)
a AS (SELECT order_id, sum(price) AS gmv, sum(price + freight_value) AS articles_transport
      FROM dw.fact_ventes GROUP BY order_id),
p AS (SELECT order_id, sum(payment_value) AS paiements FROM dw.fact_paiements GROUP BY order_id),
correct AS (
    SELECT sum(a.gmv) AS gmv, sum(a.articles_transport) AS articles_transport, sum(p.paiements) AS paiements
    FROM a FULL JOIN p USING (order_id)
),
-- Lignes orphelines : clé de fait sans dimension correspondante (le -1 existe dans chaque dimension, il n'est donc pas orphelin)
orph AS (
    SELECT
    (SELECT count(*) FROM dw.fact_ventes f WHERE
        NOT EXISTS (SELECT 1 FROM dw.dim_date d WHERE d.date_key = f.date_achat_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_date d WHERE d.date_key = f.date_limite_exped_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_client d WHERE d.client_key = f.client_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_vendeur d WHERE d.vendeur_key = f.vendeur_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_produit d WHERE d.produit_key = f.produit_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_geographie d WHERE d.geographie_key = f.geographie_client_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_geographie d WHERE d.geographie_key = f.geographie_vendeur_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_statut_commande d WHERE d.statut_key = f.statut_key)) AS ventes,
    (SELECT count(*) FROM dw.fact_commandes f WHERE
        NOT EXISTS (SELECT 1 FROM dw.dim_date d WHERE d.date_key = f.date_achat_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_date d WHERE d.date_key = f.date_approbation_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_date d WHERE d.date_key = f.date_transporteur_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_date d WHERE d.date_key = f.date_livraison_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_date d WHERE d.date_key = f.date_estimee_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_client d WHERE d.client_key = f.client_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_geographie d WHERE d.geographie_key = f.geographie_client_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_statut_commande d WHERE d.statut_key = f.statut_key)) AS commandes,
    (SELECT count(*) FROM dw.fact_paiements f WHERE
        NOT EXISTS (SELECT 1 FROM dw.dim_date d WHERE d.date_key = f.date_achat_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_client d WHERE d.client_key = f.client_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_statut_commande d WHERE d.statut_key = f.statut_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_moyen_paiement d WHERE d.moyen_paiement_key = f.moyen_paiement_key)) AS paiements,
    (SELECT count(*) FROM dw.fact_evaluations f WHERE
        NOT EXISTS (SELECT 1 FROM dw.dim_date d WHERE d.date_key = f.date_creation_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_date d WHERE d.date_key = f.date_reponse_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_client d WHERE d.client_key = f.client_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_geographie d WHERE d.geographie_key = f.geographie_client_key)
     OR NOT EXISTS (SELECT 1 FROM dw.dim_statut_commande d WHERE d.statut_key = f.statut_key)) AS evaluations
),
-- Chaque fait joint à TOUTES ses dimensions : le nombre de lignes ne doit pas bouger
jv AS (
    SELECT count(*) AS n, sum(f.price) AS s
    FROM dw.fact_ventes f
    JOIN dw.dim_date da ON da.date_key = f.date_achat_key
    JOIN dw.dim_date dl ON dl.date_key = f.date_limite_exped_key
    JOIN dw.dim_client dc ON dc.client_key = f.client_key
    JOIN dw.dim_vendeur dv ON dv.vendeur_key = f.vendeur_key
    JOIN dw.dim_produit dp ON dp.produit_key = f.produit_key
    JOIN dw.dim_geographie gc ON gc.geographie_key = f.geographie_client_key
    JOIN dw.dim_geographie gv ON gv.geographie_key = f.geographie_vendeur_key
    JOIN dw.dim_statut_commande ds ON ds.statut_key = f.statut_key
),
jc AS (
    SELECT count(*) AS n, sum(f.gmv) AS s
    FROM dw.fact_commandes f
    JOIN dw.dim_date d1 ON d1.date_key = f.date_achat_key
    JOIN dw.dim_date d2 ON d2.date_key = f.date_approbation_key
    JOIN dw.dim_date d3 ON d3.date_key = f.date_transporteur_key
    JOIN dw.dim_date d4 ON d4.date_key = f.date_livraison_key
    JOIN dw.dim_date d5 ON d5.date_key = f.date_estimee_key
    JOIN dw.dim_client dc ON dc.client_key = f.client_key
    JOIN dw.dim_geographie gc ON gc.geographie_key = f.geographie_client_key
    JOIN dw.dim_statut_commande ds ON ds.statut_key = f.statut_key
),
jp AS (
    SELECT count(*) AS n, sum(f.payment_value) AS s
    FROM dw.fact_paiements f
    JOIN dw.dim_date da ON da.date_key = f.date_achat_key
    JOIN dw.dim_client dc ON dc.client_key = f.client_key
    JOIN dw.dim_statut_commande ds ON ds.statut_key = f.statut_key
    JOIN dw.dim_moyen_paiement dm ON dm.moyen_paiement_key = f.moyen_paiement_key
),
je AS (
    SELECT count(*) AS n, sum(f.nb_evaluations) AS s
    FROM dw.fact_evaluations f
    JOIN dw.dim_date d1 ON d1.date_key = f.date_creation_key
    JOIN dw.dim_date d2 ON d2.date_key = f.date_reponse_key
    JOIN dw.dim_client dc ON dc.client_key = f.client_key
    JOIN dw.dim_geographie gc ON gc.geographie_key = f.geographie_client_key
    JOIN dw.dim_statut_commande ds ON ds.statut_key = f.statut_key
),
fk AS (
    SELECT count(*) FILTER (WHERE conrelid = 'dw.fact_ventes'::regclass)      AS ventes,
           count(*) FILTER (WHERE conrelid = 'dw.fact_commandes'::regclass)   AS commandes,
           count(*) FILTER (WHERE conrelid = 'dw.fact_paiements'::regclass)   AS paiements,
           count(*) FILTER (WHERE conrelid = 'dw.fact_evaluations'::regclass) AS evaluations
    FROM pg_constraint WHERE contype = 'f'
),
res (ord, test, verification, observe, ok) AS (

-- ============================ Q26 : implémentation physique ============================
SELECT 1, 'Q26', 'tables du schéma dw (7 dimensions + 4 faits + dim_client_scd2)',
       (SELECT count(*) FROM information_schema.tables WHERE table_schema = 'dw' AND table_type = 'BASE TABLE')::text,
       (SELECT count(*) FROM information_schema.tables WHERE table_schema = 'dw' AND table_type = 'BASE TABLE') = 12
UNION ALL
SELECT 2, 'Q26', 'vues de rôles de dim_date',
       (SELECT count(*) FROM information_schema.views WHERE table_schema = 'dw' AND table_name LIKE 'dim\_date\_%')::text,
       (SELECT count(*) FROM information_schema.views WHERE table_schema = 'dw' AND table_name LIKE 'dim\_date\_%') = 8
UNION ALL
SELECT 3, 'Q26', 'clés primaires des 4 faits',
       (SELECT count(*) FROM pg_constraint WHERE contype = 'p' AND conrelid IN
            ('dw.fact_ventes'::regclass, 'dw.fact_commandes'::regclass, 'dw.fact_paiements'::regclass, 'dw.fact_evaluations'::regclass))::text,
       (SELECT count(*) FROM pg_constraint WHERE contype = 'p' AND conrelid IN
            ('dw.fact_ventes'::regclass, 'dw.fact_commandes'::regclass, 'dw.fact_paiements'::regclass, 'dw.fact_evaluations'::regclass)) = 4
UNION ALL
SELECT 4, 'Q26', 'clés étrangères par fait (ventes ; commandes ; paiements ; évaluations)',
       fk.ventes || ' ; ' || fk.commandes || ' ; ' || fk.paiements || ' ; ' || fk.evaluations,
       (fk.ventes, fk.commandes, fk.paiements, fk.evaluations) = (8, 8, 4, 5)
FROM fk
UNION ALL
SELECT 5, 'Q26', 'index sur les clés étrangères des faits (ix_*)',
       (SELECT count(*) FROM pg_indexes WHERE schemaname = 'dw' AND indexname LIKE 'ix\_%')::text,
       (SELECT count(*) FROM pg_indexes WHERE schemaname = 'dw' AND indexname LIKE 'ix\_%') = 26

-- ============================ Q28 : clés primaires ============================
UNION ALL
SELECT 10, 'Q28', 'fact_ventes : lignes = clés distinctes',
       count(*) || ' = ' || count(DISTINCT (order_id, order_item_id)),
       count(*) = count(DISTINCT (order_id, order_item_id)) FROM dw.fact_ventes
UNION ALL
SELECT 11, 'Q28', 'fact_commandes : lignes = clés distinctes',
       count(*) || ' = ' || count(DISTINCT order_id),
       count(*) = count(DISTINCT order_id) FROM dw.fact_commandes
UNION ALL
SELECT 12, 'Q28', 'fact_paiements : lignes = clés distinctes',
       count(*) || ' = ' || count(DISTINCT (order_id, payment_sequential)),
       count(*) = count(DISTINCT (order_id, payment_sequential)) FROM dw.fact_paiements
UNION ALL
SELECT 13, 'Q28', 'fact_evaluations : lignes = clés distinctes',
       count(*) || ' = ' || count(DISTINCT review_id),
       count(*) = count(DISTINCT review_id) FROM dw.fact_evaluations

-- ============================ Q28 : orphelins et membres inconnus ============================
UNION ALL
SELECT 14, 'Q28', 'lignes orphelines (ventes ; commandes ; paiements ; évaluations)',
       ventes || ' ; ' || commandes || ' ; ' || paiements || ' ; ' || evaluations,
       ventes + commandes + paiements + evaluations = 0 FROM orph
UNION ALL
SELECT 15, 'Q28', 'client inconnu (-1) dans les 4 faits',
       (SELECT count(*) FROM dw.fact_ventes WHERE client_key = -1) || ' ; '
    || (SELECT count(*) FROM dw.fact_commandes WHERE client_key = -1) || ' ; '
    || (SELECT count(*) FROM dw.fact_paiements WHERE client_key = -1) || ' ; '
    || (SELECT count(*) FROM dw.fact_evaluations WHERE client_key = -1),
       (SELECT count(*) FROM dw.fact_ventes WHERE client_key = -1)
     + (SELECT count(*) FROM dw.fact_commandes WHERE client_key = -1)
     + (SELECT count(*) FROM dw.fact_paiements WHERE client_key = -1)
     + (SELECT count(*) FROM dw.fact_evaluations WHERE client_key = -1) = 0
UNION ALL
SELECT 16, 'Q28', 'commandes avec géographie client inconnue (-1) = commandes dont le préfixe postal est absent de geolocation',
       (SELECT count(*) FROM dw.fact_commandes WHERE geographie_client_key = -1)::text,
       (SELECT count(*) FROM dw.fact_commandes WHERE geographie_client_key = -1) =
       (SELECT count(*) FROM clean_final.orders o JOIN clean_final.customers c USING (customer_id)
        WHERE NOT EXISTS (SELECT 1 FROM clean_final.geolocation g WHERE g.geolocation_zip_code_prefix = c.customer_zip_code_prefix))
UNION ALL
SELECT 17, 'Q28', 'commandes sans date de livraison : date_livraison_key = -1 et délai NULL concordent',
       count(*) FILTER (WHERE date_livraison_key = -1) || ' = ' || count(*) FILTER (WHERE delai_livraison_jours IS NULL),
       count(*) FILTER (WHERE date_livraison_key = -1) = count(*) FILTER (WHERE delai_livraison_jours IS NULL)
FROM dw.fact_commandes

-- ============================ Q28 : volumes et montants ============================
UNION ALL
SELECT 20, 'Q28', 'volumes des 4 faits (ventes / commandes / paiements / évaluations)',
       (SELECT count(*) FROM dw.fact_ventes) || ' / ' || (SELECT count(*) FROM dw.fact_commandes) || ' / '
    || (SELECT count(*) FROM dw.fact_paiements) || ' / ' || (SELECT count(*) FROM dw.fact_evaluations),
       ((SELECT count(*) FROM dw.fact_ventes), (SELECT count(*) FROM dw.fact_commandes),
        (SELECT count(*) FROM dw.fact_paiements), (SELECT count(*) FROM dw.fact_evaluations)) = (112650, 99441, 103877, 98410)
UNION ALL
SELECT 21, 'Q28', 'GMV : fact_ventes = fact_commandes = référence',
       (SELECT sum(price) FROM dw.fact_ventes)::text || ' ; ' || (SELECT sum(gmv) FROM dw.fact_commandes)::text,
       (SELECT sum(price) FROM dw.fact_ventes) = 13591643.70 AND (SELECT sum(gmv) FROM dw.fact_commandes) = 13591643.70
UNION ALL
SELECT 22, 'Q28', 'transport : fact_ventes = fact_commandes = référence',
       (SELECT sum(freight_value) FROM dw.fact_ventes)::text || ' ; ' || (SELECT sum(transport) FROM dw.fact_commandes)::text,
       (SELECT sum(freight_value) FROM dw.fact_ventes) = 2251909.54 AND (SELECT sum(transport) FROM dw.fact_commandes) = 2251909.54
UNION ALL
SELECT 23, 'Q28', 'total des paiements = référence',
       (SELECT sum(payment_value) FROM dw.fact_paiements)::text,
       (SELECT sum(payment_value) FROM dw.fact_paiements) = 16008872.12
UNION ALL
SELECT 24, 'Q28', 'articles : somme de nb_articles (commandes) = lignes de fact_ventes',
       (SELECT sum(nb_articles) FROM dw.fact_commandes) || ' = ' || (SELECT count(*) FROM dw.fact_ventes),
       (SELECT sum(nb_articles) FROM dw.fact_commandes) = (SELECT count(*) FROM dw.fact_ventes)
UNION ALL
SELECT 25, 'Q28', 'commandes sans article conservées, mesures à 0',
       (SELECT count(*) FROM dw.fact_commandes WHERE nb_articles = 0 AND gmv = 0 AND transport = 0)::text,
       (SELECT count(*) FROM dw.fact_commandes WHERE nb_articles = 0 AND gmv = 0 AND transport = 0) = 775
UNION ALL
SELECT 26, 'Q28', 'commandes évaluées : is_latest_review_of_order = commandes distinctes',
       (SELECT sum(is_latest_review_of_order) FROM dw.fact_evaluations) || ' = '
    || (SELECT count(DISTINCT order_id) FROM dw.fact_evaluations),
       (SELECT sum(is_latest_review_of_order) FROM dw.fact_evaluations) =
       (SELECT count(DISTINCT order_id) FROM dw.fact_evaluations)

-- ============================ Q28 : les jointures aux dimensions ne multiplient pas les lignes ============================
UNION ALL
SELECT 30, 'Q28', 'fact_ventes jointe à ses 7 dimensions (8 jointures) : lignes ; GMV',
       jv.n || ' ; ' || jv.s, jv.n = 112650 AND jv.s = 13591643.70 FROM jv
UNION ALL
SELECT 31, 'Q28', 'fact_commandes jointe à ses 6 dimensions (8 jointures) : lignes ; GMV',
       jc.n || ' ; ' || jc.s, jc.n = 99441 AND jc.s = 13591643.70 FROM jc
UNION ALL
SELECT 32, 'Q28', 'fact_paiements jointe à ses 4 dimensions : lignes ; total',
       jp.n || ' ; ' || jp.s, jp.n = 103877 AND jp.s = 16008872.12 FROM jp
UNION ALL
SELECT 33, 'Q28', 'fact_evaluations jointe à ses 5 dimensions : lignes ; évaluations',
       je.n || ' ; ' || je.s, je.n = 98410 AND je.s = 98410 FROM je

-- ============================ Q28 : double comptabilisation (ventes x paiements) ============================
UNION ALL
SELECT 40, 'Q28', 'jointure naïve ventes x paiements sur order_id : GMV gonflé (naïf ; correct)',
       naif.articles || ' ; ' || correct.gmv,
       naif.articles > correct.gmv AND correct.gmv = 13591643.70 FROM naif, correct
UNION ALL
SELECT 41, 'Q28', 'jointure naïve ventes x paiements sur order_id : paiements faussés (naïf ; correct)',
       naif.paiements || ' ; ' || correct.paiements,
       naif.paiements <> correct.paiements AND correct.paiements = 16008872.12 FROM naif, correct
UNION ALL
SELECT 42, 'Q28', 'agrégation au grain commande puis jointure : écart paiements - (articles + transport) = pont de la Partie 3',
       (correct.paiements - correct.articles_transport)::text,
       correct.paiements - correct.articles_transport = 165318.88 FROM correct
)
SELECT test, verification, observe, CASE WHEN ok THEN 'OK' ELSE 'ECHEC' END AS resultat
FROM res
ORDER BY ord;