-- ============================================================
-- Parties 7 et 9 : validation SQL indépendante des résultats des scripts Python
-- Calcul direct sur clean_final (sans passer par le DW ni par Python).
-- À lancer dans DBeaver, requête par requête, et à comparer aux valeurs « attendu »
-- (tirées de docs/partie7.md et de la sortie de etl/analyse_partie9.py).
-- ATTENTION : fichier NON exécuté. Les noms de tables et de colonnes de clean_final (order_items, reviews,
-- translation, products.product_weight_g...) sont ceux du dataset Olist d'origine : à vérifier contre ton schéma.
-- Une ligne en écart est à investiguer, pas à ignorer.
-- ============================================================

-- ----------------------- Partie 7 -----------------------

-- P7-1 : GMV, commandes avec articles et panier moyen, janvier-août 2017 puis 2018
-- attendu : les valeurs de q60_yoy_jan_aout.csv et de resume_partie7.csv (GMV, commandes et panier moyen
-- janvier-août 2017 puis 2018). Écart possible : q60 compte aussi les commandes annulées, comme ici.
SELECT EXTRACT(year FROM o.order_purchase_timestamp)::int AS annee,
       ROUND(SUM(i.price), 2)                               AS gmv,
       COUNT(DISTINCT i.order_id)                           AS commandes,
       ROUND(SUM(i.price) / COUNT(DISTINCT i.order_id), 2)  AS panier_moyen
FROM clean_final.order_items i
JOIN clean_final.orders o USING (order_id)
WHERE (o.order_purchase_timestamp >= '2017-01-01' AND o.order_purchase_timestamp < '2017-09-01')
   OR (o.order_purchase_timestamp >= '2018-01-01' AND o.order_purchase_timestamp < '2018-09-01')
GROUP BY 1
ORDER BY 1;

-- P7-2 : commandes contenant à la fois home_confort et bed_bath_table (attendu 43)
WITH cat AS (
  SELECT DISTINCT i.order_id, COALESCE(t.product_category_name_english, 'not_specified') AS categorie
  FROM clean_final.order_items i
  JOIN clean_final.products p USING (product_id)
  LEFT JOIN clean_final.translation t ON t.product_category_name = p.product_category_name
)
SELECT COUNT(*) AS commandes_home_confort_et_bed_bath_table
FROM cat a
JOIN cat b USING (order_id)
WHERE a.categorie = 'home_confort' AND b.categorie = 'bed_bath_table';

-- ----------------------- Partie 9 -----------------------

-- P9-1 : livraison à temps et en retard (attendu : 96 470 livrées et taux de retard 0,0677 ; à temps et en retard = à comparer à l'indicateur 52)
SELECT COUNT(*) AS livrees,
       COUNT(*) FILTER (WHERE order_delivered_customer_date::date <= order_estimated_delivery_date::date) AS a_temps,
       COUNT(*) FILTER (WHERE order_delivered_customer_date::date >  order_estimated_delivery_date::date) AS en_retard,
       ROUND((COUNT(*) FILTER (WHERE order_delivered_customer_date::date > order_estimated_delivery_date::date))::numeric
             / COUNT(*), 4) AS taux_retard
FROM clean_final.orders
WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL;

-- P9-2 : délais moyens des 3 étapes, en jours (attendu 0,43 ; 2,85 ; 9,33)
SELECT ROUND((AVG(EXTRACT(epoch FROM order_approved_at - order_purchase_timestamp) / 86400)
              FILTER (WHERE order_approved_at >= order_purchase_timestamp))::numeric, 2)          AS approbation_j,
       ROUND((AVG(EXTRACT(epoch FROM order_delivered_carrier_date - order_approved_at) / 86400)
              FILTER (WHERE order_delivered_carrier_date >= order_approved_at))::numeric, 2)      AS preparation_j,
       ROUND((AVG(EXTRACT(epoch FROM order_delivered_customer_date - order_delivered_carrier_date) / 86400)
              FILTER (WHERE order_delivered_customer_date >= order_delivered_carrier_date))::numeric, 2) AS transport_j
FROM clean_final.orders
WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL;

-- P9-3 : score et évaluations négatives, à temps contre en retard
-- attendu : à temps = 88 984 ; 4,29 ; 0,092   |   en retard = 6 345 ; 2,27 ; 0,624
SELECT (o.order_delivered_customer_date::date <= o.order_estimated_delivery_date::date) AS a_temps,
       COUNT(*)                                          AS commandes,
       ROUND(AVG(r.review_score), 2)                     AS score_moyen,
       ROUND(AVG((r.review_score <= 2)::int), 3)         AS taux_negatif
FROM clean_final.orders o
JOIN clean_final.reviews r ON r.order_id = o.order_id AND r.is_latest_review_of_order = 1
WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
GROUP BY 1
ORDER BY 1;

-- P9-4 : corrélation poids / frais de transport au grain commande (attendu 95 307 commandes ; 0,64)
WITH c AS (
  SELECT i.order_id,
         SUM(i.freight_value) AS transport,
         SUM(p.product_weight_g) AS poids,
         BOOL_OR(p.product_weight_g IS NULL OR p.product_weight_g = 0) AS poids_manquant
  FROM clean_final.order_items i
  JOIN clean_final.products p USING (product_id)
  GROUP BY 1
)
SELECT COUNT(*) AS commandes,
       ROUND(CORR(c.poids, c.transport)::numeric, 2) AS corr_poids_transport
FROM c
JOIN clean_final.orders o USING (order_id)
JOIN clean_final.reviews r ON r.order_id = o.order_id AND r.is_latest_review_of_order = 1
WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
  AND NOT c.poids_manquant AND c.poids > 0;

-- P9-5 : taux de violation des SLA simulés 2 / 5 / 15 jours, en %
-- attendu : approbation 5,2 ; préparation 14,7 ; transport 15,6 ; promesse 6,8 ; au moins une étape 31,4
WITH d AS (
  SELECT CASE WHEN order_approved_at >= order_purchase_timestamp
              THEN EXTRACT(epoch FROM order_approved_at - order_purchase_timestamp) / 86400 END AS a,
         CASE WHEN order_delivered_carrier_date >= order_approved_at
              THEN EXTRACT(epoch FROM order_delivered_carrier_date - order_approved_at) / 86400 END AS p,
         CASE WHEN order_delivered_customer_date >= order_delivered_carrier_date
              THEN EXTRACT(epoch FROM order_delivered_customer_date - order_delivered_carrier_date) / 86400 END AS t,
         (order_delivered_customer_date::date > order_estimated_delivery_date::date) AS promesse
  FROM clean_final.orders
  WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL
)
SELECT ROUND(100 * AVG((a > 2)::int), 1)  AS viol_approbation_pct,
       ROUND(100 * AVG((p > 5)::int), 1)  AS viol_preparation_pct,
       ROUND(100 * AVG((t > 15)::int), 1) AS viol_transport_pct,
       ROUND(100 * AVG(promesse::int), 1) AS viol_promesse_pct,
       ROUND(100 * AVG((COALESCE(a > 2, false) OR COALESCE(p > 5, false) OR COALESCE(t > 15, false))::int), 1) AS viol_une_etape_pct
FROM d;
