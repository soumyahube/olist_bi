-- ============================================================
-- Partie 6 : validation SQL indépendante des KPI 35 à 59
-- Source : schéma clean_final (tables orders, order_items, payments,
--          reviews, customers, sellers). Valeurs « attendues » = valeurs lues
--          dans le modèle Power BI (olist_bi_part1.pbix) et dans la Partie 2.
--
-- Pour valider un mois précis :
--   * requêtes qui lisent orders (ou orders jointe) : ajouter
--       AND o.order_purchase_timestamp >= '2018-03-01' AND o.order_purchase_timestamp < '2018-04-01'
--   * requêtes sur order_items ou payments seuls : joindre d'abord orders (JOIN ... USING (order_id))
--   * Q55 (évaluations) : filtrer sur review_creation_date, pas sur l'achat
--   Le bloc « Contrôle mensuel » en fin de fichier fait déjà mars 2018 pour plusieurs KPI.
-- ============================================================

-- Q35 : GMV (attendu 13 591 643,70)
SELECT ROUND(SUM(price)::numeric, 2) AS gmv
FROM clean_final.order_items;

-- Q35 bis : GMV hors annulées/indisponibles et poids des exclues
SELECT
  ROUND(SUM(i.price)::numeric, 2)                                         AS gmv_total,
  ROUND(SUM(i.price) FILTER (WHERE o.order_status NOT IN ('canceled','unavailable'))::numeric, 2) AS gmv_hors_annulees,
  ROUND(SUM(i.price) FILTER (WHERE o.order_status IN ('canceled','unavailable'))::numeric, 2)     AS gmv_annulees_indispo,
  COUNT(DISTINCT i.order_id) FILTER (WHERE o.order_status IN ('canceled','unavailable'))          AS commandes_annulees_avec_articles
FROM clean_final.order_items i
JOIN clean_final.orders o USING (order_id);

-- Q36 : ventes livrées
SELECT ROUND(SUM(i.price)::numeric, 2) AS gmv_livre
FROM clean_final.order_items i
JOIN clean_final.orders o USING (order_id)
WHERE o.order_status = 'delivered';

-- Q37 : transport (attendu 2 251 909,54)
SELECT ROUND(SUM(freight_value)::numeric, 2) AS transport
FROM clean_final.order_items;

-- Q38 : paiements (attendu 16 008 872,12)
SELECT ROUND(SUM(payment_value)::numeric, 2) AS paiements
FROM clean_final.payments;

-- Q39 : commandes (attendu 99 441 ; livrées 96 478 ; 98 666 avec articles)
SELECT
  COUNT(*)                                          AS nb_commandes,
  COUNT(*) FILTER (WHERE order_status = 'delivered') AS nb_livrees,
  (SELECT COUNT(DISTINCT order_id) FROM clean_final.order_items) AS nb_commandes_avec_articles
FROM clean_final.orders;

-- Q40 : articles (attendu 112 650)
SELECT COUNT(*) AS nb_articles FROM clean_final.order_items;

-- Q41 : panier moyen (attendu 137,75 ; variante naïve 136,68)
SELECT
  ROUND((SUM(price) / COUNT(DISTINCT order_id))::numeric, 2)                              AS panier_moyen,
  ROUND((SUM(price) / (SELECT COUNT(*) FROM clean_final.orders))::numeric, 2)             AS panier_moyen_naif
FROM clean_final.order_items;

-- Q42 : GMV mensuel, MoM, YoY (mois de la date d'achat)
WITH m AS (
  SELECT date_trunc('month', o.order_purchase_timestamp)::date AS mois,
         SUM(i.price) AS gmv
  FROM clean_final.order_items i
  JOIN clean_final.orders o USING (order_id)
  GROUP BY 1
)
SELECT a.mois, ROUND(a.gmv::numeric,2) AS gmv,
       ROUND((a.gmv / NULLIF(p.gmv,0) - 1)::numeric, 4) AS mom,
       ROUND((a.gmv / NULLIF(y.gmv,0) - 1)::numeric, 4) AS yoy
FROM m a
LEFT JOIN m p ON p.mois = (a.mois - INTERVAL '1 month')::date
LEFT JOIN m y ON y.mois = (a.mois - INTERVAL '12 months')::date
ORDER BY a.mois;

-- Q43 : YTD et glissant 12 mois
WITH m AS (
  SELECT date_trunc('month', o.order_purchase_timestamp)::date AS mois,
         SUM(i.price) AS gmv
  FROM clean_final.order_items i
  JOIN clean_final.orders o USING (order_id)
  GROUP BY 1
)
SELECT mois,
       ROUND(SUM(gmv) OVER (PARTITION BY EXTRACT(year FROM mois) ORDER BY mois)::numeric, 2) AS gmv_ytd,
       -- fenêtre calendaire (RANGE) : robuste aux mois absents en 2016 ; comparer à DAX à partir de déc. 2017
       ROUND(SUM(gmv) OVER (ORDER BY mois RANGE BETWEEN INTERVAL '11 months' PRECEDING AND CURRENT ROW)::numeric, 2) AS gmv_12m_glissant
FROM m ORDER BY mois;
-- attendu : YTD juin 2018 = 5 635 712,25 ; glissant août 2018 = 10 428 712,46

-- Q44 : taux d'annulation (attendu 625 / 99 441 = 0,006285)
SELECT COUNT(*) FILTER (WHERE order_status = 'canceled') AS annulees,
       COUNT(*) AS total,
       ROUND((COUNT(*) FILTER (WHERE order_status = 'canceled'))::numeric / COUNT(*), 6) AS taux_annulation
FROM clean_final.orders;

-- Q45 : clients uniques (attendu 96 096) et actifs 12 mois (fin août 2018)
SELECT COUNT(DISTINCT c.customer_unique_id) AS clients_uniques
FROM clean_final.orders o JOIN clean_final.customers c USING (customer_id);

SELECT COUNT(DISTINCT c.customer_unique_id) AS clients_actifs_12m
FROM clean_final.orders o JOIN clean_final.customers c USING (customer_id)
WHERE o.order_purchase_timestamp >= DATE '2017-09-01'      -- 12 mois se terminant le 31/08/2018, comme DATESINPERIOD
  AND o.order_purchase_timestamp <  DATE '2018-09-01';
-- attendu : 74 030

-- Q46 : nouveaux et récurrents par mois (attendu mars 2018 : 7 115 ; 6 965 ; 150 ; somme des nouveaux = 96 096)
WITH cmd AS (
  SELECT c.customer_unique_id AS pers,
         date_trunc('month', o.order_purchase_timestamp)::date AS mois
  FROM clean_final.orders o JOIN clean_final.customers c USING (customer_id)
), prem AS (
  SELECT pers, MIN(mois) AS mois_1er FROM cmd GROUP BY pers
), actifs AS (
  SELECT mois, COUNT(DISTINCT pers) AS clients_uniques FROM cmd GROUP BY mois
), nouv AS (
  SELECT mois_1er AS mois, COUNT(*) AS nouveaux FROM prem GROUP BY mois_1er
)
SELECT a.mois, a.clients_uniques, COALESCE(n.nouveaux,0) AS nouveaux,
       a.clients_uniques - COALESCE(n.nouveaux,0) AS recurrents
FROM actifs a LEFT JOIN nouv n USING (mois)
ORDER BY a.mois;

-- Q47 : réachat (attendu 2 997 ; 0,0312 ; fréquence 1,0348)
WITH p AS (
  SELECT c.customer_unique_id AS pers, COUNT(*) AS nb
  FROM clean_final.orders o JOIN clean_final.customers c USING (customer_id)
  GROUP BY 1
)
SELECT COUNT(*) AS clients,
       COUNT(*) FILTER (WHERE nb >= 2) AS clients_2plus,
       ROUND((COUNT(*) FILTER (WHERE nb >= 2))::numeric / COUNT(*), 4) AS taux_reachat,
       ROUND(SUM(nb)::numeric / COUNT(*), 4) AS frequence_moyenne
FROM p;

-- Q48 : valeur historique moyenne par client acheteur (attendu 142,44 ; 95 420 clients acheteurs)
SELECT ROUND((SUM(i.price) / COUNT(DISTINCT c.customer_unique_id))::numeric, 2) AS valeur_moyenne_client
FROM clean_final.order_items i
JOIN clean_final.orders o USING (order_id)
JOIN clean_final.customers c ON c.customer_id = o.customer_id;

-- Q49 : matrice de rétention (attendu cohorte 2018-01 : 7 025 clients à rang 0 ; 24 à rang 1 = 0,0034)
WITH cmd AS (
  SELECT c.customer_unique_id AS pers,
         date_trunc('month', o.order_purchase_timestamp)::date AS mois
  FROM clean_final.orders o JOIN clean_final.customers c USING (customer_id)
), coh AS (
  SELECT pers, MIN(mois) AS cohorte FROM cmd GROUP BY pers
), act AS (
  SELECT DISTINCT k.cohorte, c.pers,
         (EXTRACT(year FROM c.mois)*12 + EXTRACT(month FROM c.mois)
        - EXTRACT(year FROM k.cohorte)*12 - EXTRACT(month FROM k.cohorte))::int AS rang
  FROM cmd c JOIN coh k USING (pers)
)
SELECT cohorte, rang,
       COUNT(*) AS clients,
       ROUND(COUNT(*)::numeric / FIRST_VALUE(COUNT(*)) OVER (PARTITION BY cohorte ORDER BY rang), 4) AS retention
FROM act
WHERE cohorte + (rang || ' months')::interval <= DATE '2018-08-01'   -- périodes observables seulement
GROUP BY cohorte, rang
ORDER BY cohorte, rang;

-- Q50 : délais moyens en jours, par étape, chronologie cohérente de l'étape uniquement
--       (mêmes règles que dw_ajout_delais_q50.sql, donc que les colonnes du modèle)
SELECT
  ROUND(AVG(EXTRACT(epoch FROM order_approved_at - order_purchase_timestamp)/86400)
        FILTER (WHERE order_approved_at >= order_purchase_timestamp)::numeric, 3) AS delai_approbation_j,
  ROUND(AVG(EXTRACT(epoch FROM order_delivered_carrier_date - order_approved_at)/86400)
        FILTER (WHERE order_delivered_carrier_date >= order_approved_at)::numeric, 3) AS delai_preparation_j,
  ROUND(AVG(EXTRACT(epoch FROM order_delivered_customer_date - order_delivered_carrier_date)/86400)
        FILTER (WHERE order_delivered_customer_date >= order_delivered_carrier_date)::numeric, 3) AS delai_transport_j
FROM clean_final.orders
WHERE order_status = 'delivered';

-- Q51 : délai de livraison moyen, médian, P90 (attendu 12,559 ; 10,220 ; 23,100)
SELECT
  ROUND(AVG(d)::numeric, 3) AS moyen,
  ROUND((percentile_cont(0.5) WITHIN GROUP (ORDER BY d))::numeric, 3) AS mediane,
  ROUND((percentile_cont(0.9) WITHIN GROUP (ORDER BY d))::numeric, 3) AS p90
FROM (
  SELECT EXTRACT(epoch FROM order_delivered_customer_date - order_purchase_timestamp)/86400 AS d
  FROM clean_final.orders
  WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL
) t;

-- Q52 et Q53 : à temps, retard, retard moyen (attendu 96 470 ; 89 936 ; 6 534 ; 0,9323 ; 0,0677 ; 10,620)
WITH l AS (
  SELECT (order_delivered_customer_date::date - order_estimated_delivery_date::date) AS ecart
  FROM clean_final.orders
  WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL
)
SELECT COUNT(*) AS livrees_evaluables,
       COUNT(*) FILTER (WHERE ecart <= 0) AS a_temps,
       COUNT(*) FILTER (WHERE ecart > 0)  AS en_retard,
       ROUND((COUNT(*) FILTER (WHERE ecart <= 0))::numeric / COUNT(*), 4) AS taux_a_temps,
       ROUND((COUNT(*) FILTER (WHERE ecart > 0))::numeric / COUNT(*), 4)  AS taux_retard,
       ROUND((AVG(ecart) FILTER (WHERE ecart > 0))::numeric, 3)           AS retard_moyen_j
FROM l;

-- Q54 : ratio transport / produits (attendu 0,1657)
SELECT ROUND((SUM(freight_value) / SUM(price))::numeric, 4) AS ratio_transport
FROM clean_final.order_items;

-- Q55 : score moyen (attendu 4,0888 ; 98 410 ; taux négatif 0,1463)
SELECT ROUND(AVG(review_score)::numeric, 4) AS score_moyen,
       COUNT(*) AS nb_evaluations,
       ROUND((COUNT(*) FILTER (WHERE review_score <= 2))::numeric / COUNT(*), 4) AS taux_negatif
FROM clean_final.reviews;

-- Q55 bis : variante de la lineage (dernier avis de chaque commande, hors avis créés avant l'achat)
-- attendu : 98 085 avis ; 4,0897 ; 0,1461
SELECT ROUND(AVG(review_score)::numeric, 4) AS score_moyen, COUNT(*) AS nb_evaluations,
       ROUND((COUNT(*) FILTER (WHERE review_score <= 2))::numeric / COUNT(*), 4) AS taux_negatif
FROM clean_final.reviews
WHERE is_latest_review_of_order = 1 AND dq_avant_achat = 0;

-- Q56 : taux de commandes évaluées (attendu 98 128 / 99 441 = 0,9868)
SELECT COUNT(DISTINCT r.order_id) AS commandes_evaluees,
       (SELECT COUNT(*) FROM clean_final.orders) AS commandes,
       ROUND(COUNT(DISTINCT r.order_id)::numeric / (SELECT COUNT(*) FROM clean_final.orders), 4) AS taux
FROM clean_final.reviews r;

-- Q57 : vendeurs actifs et contribution du top 10 (attendu 3 095 ; 1 787 241,74 ; 0,1315)
WITH s AS (
  SELECT seller_id, SUM(price) AS gmv FROM clean_final.order_items GROUP BY 1
), top AS (
  SELECT gmv FROM s ORDER BY gmv DESC LIMIT 10
)
SELECT (SELECT COUNT(*) FROM s) AS vendeurs_actifs,
       ROUND((SELECT SUM(gmv) FROM top)::numeric, 2) AS gmv_top10,
       ROUND(((SELECT SUM(gmv) FROM top) / (SELECT SUM(gmv) FROM s))::numeric, 4) AS contribution_top10;

-- Q58 : répartition par moyen et mensualités
--       (attendu carte 12 542 084,19 / 0,7834 / 3,507 ; boleto 0,1792 ; voucher 0,0237 ; débit 0,0136)
SELECT payment_type,
       ROUND(SUM(payment_value)::numeric, 2) AS montant,
       ROUND((SUM(payment_value) / SUM(SUM(payment_value)) OVER ())::numeric, 4) AS part,
       ROUND(AVG(payment_installments)::numeric, 3) AS mensualites_moyennes
FROM clean_final.payments
GROUP BY payment_type
ORDER BY montant DESC;

-- Q59 : rapprochement au grain commande, périmètre commun articles + paiements
--       (attendu 98 665 ; 303 ; 264 ; 39 ; écart net 2 870,39). Ici numeric(12,2) : pas d'artefact flottant.
WITH a AS (
  SELECT order_id, SUM(price) + SUM(freight_value) AS total_articles
  FROM clean_final.order_items GROUP BY 1
), p AS (
  SELECT order_id, SUM(payment_value) AS total_paiements
  FROM clean_final.payments GROUP BY 1
)
SELECT COUNT(*) AS commandes_comparables,
       COUNT(*) FILTER (WHERE ABS(p.total_paiements - a.total_articles) > 0.01) AS commandes_en_ecart,
       COUNT(*) FILTER (WHERE p.total_paiements - a.total_articles >  0.01)     AS paiements_superieurs,
       COUNT(*) FILTER (WHERE p.total_paiements - a.total_articles < -0.01)     AS paiements_inferieurs,
       ROUND(SUM(p.total_paiements - a.total_articles)::numeric, 2)             AS ecart_net
FROM a JOIN p USING (order_id);


-- ============================================================
-- Contrôle mensuel : mars 2018 (à comparer aux cartes Power BI filtrées sur mars 2018)
-- attendu : GMV 983 213,44 ; commandes 7 211 ; clients uniques 7 115 ; nouveaux 6 965 ; récurrents 150
-- ============================================================
WITH o AS (
  SELECT o.order_id, c.customer_unique_id AS pers
  FROM clean_final.orders o JOIN clean_final.customers c USING (customer_id)
  WHERE o.order_purchase_timestamp >= DATE '2018-03-01' AND o.order_purchase_timestamp < DATE '2018-04-01'
), prem AS (
  SELECT c.customer_unique_id AS pers, MIN(date_trunc('month', o.order_purchase_timestamp))::date AS mois_1er
  FROM clean_final.orders o JOIN clean_final.customers c USING (customer_id)
  GROUP BY 1
)
SELECT
  (SELECT ROUND(SUM(i.price)::numeric, 2) FROM clean_final.order_items i JOIN o USING (order_id)) AS gmv,
  (SELECT COUNT(*) FROM o)                                                                      AS commandes,
  (SELECT COUNT(DISTINCT pers) FROM o)                                                          AS clients_uniques,
  (SELECT COUNT(DISTINCT o.pers) FROM o JOIN prem USING (pers) WHERE prem.mois_1er = DATE '2018-03-01') AS nouveaux,
  (SELECT COUNT(DISTINCT o.pers) FROM o JOIN prem USING (pers) WHERE prem.mois_1er < DATE '2018-03-01') AS recurrents;
