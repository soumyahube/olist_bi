-- Q34 - Valeurs de référence pour valider les mesures DAX, calculées DIRECTEMENT sur clean_final
-- (sans passer par le DW ni par Power BI : un chemin de calcul indépendant).
-- À lancer dans DBeaver, puis à comparer à des cartes ou tableaux Power BI filtrés de la même façon.

WITH v AS (
    SELECT o.order_purchase_timestamp::date AS d, i.order_id, i.price, i.freight_value
    FROM clean_final.order_items i
    JOIN clean_final.orders o USING (order_id)
),
mois AS (
    SELECT date_trunc('month', d)::date AS m, sum(price) AS gmv FROM v GROUP BY 1
),
cat AS (
    SELECT coalesce(t.product_category_name_english, 'not_specified') AS categorie, sum(i.price) AS gmv
    FROM clean_final.order_items i
    JOIN clean_final.products p USING (product_id)
    LEFT JOIN clean_final.translation t ON t.product_category_name = p.product_category_name
    GROUP BY 1
)
SELECT '01 GMV total (mesure GMV)' AS controle, (SELECT sum(price) FROM v)::numeric(14,2) AS valeur
UNION ALL SELECT '02 Transport total', (SELECT sum(freight_value) FROM v)::numeric(14,2)
UNION ALL SELECT '03 Paiements total', (SELECT sum(payment_value) FROM clean_final.payments)::numeric(14,2)
UNION ALL SELECT '04 Nb commandes (toutes)', (SELECT count(*) FROM clean_final.orders)
UNION ALL SELECT '05 Nb commandes avec article', (SELECT count(DISTINCT order_id) FROM v)
UNION ALL SELECT '06 Nb articles', (SELECT count(*) FROM v)
UNION ALL SELECT '07 Panier moyen = GMV / commandes avec article', (SELECT sum(price) / count(DISTINCT order_id) FROM v)::numeric(14,2)
UNION ALL SELECT '08 GMV livré (statut delivered)',
       (SELECT sum(i.price) FROM clean_final.order_items i JOIN clean_final.orders o USING (order_id)
         WHERE o.order_status = 'delivered')::numeric(14,2)
UNION ALL SELECT '09 GMV année 2017', (SELECT sum(price) FROM v WHERE d >= '2017-01-01' AND d < '2018-01-01')::numeric(14,2)
UNION ALL SELECT '10 GMV mai 2018', (SELECT gmv FROM mois WHERE m = '2018-05-01')::numeric(14,2)
UNION ALL SELECT '11 GMV avril 2018 (mois précédent de mai : mesure GMV mois précédent)', (SELECT gmv FROM mois WHERE m = '2018-04-01')::numeric(14,2)
UNION ALL SELECT '12 MoM mai 2018 (mesure GMV MoM %)',
       (SELECT round((a.gmv - b.gmv) / b.gmv, 4) FROM mois a JOIN mois b ON b.m = a.m - interval '1 month' WHERE a.m = '2018-05-01')
UNION ALL SELECT '13 GMV mai 2017 (année précédente de mai 2018)', (SELECT gmv FROM mois WHERE m = '2017-05-01')::numeric(14,2)
UNION ALL SELECT '14 YoY mai 2018 (mesure GMV YoY %)',
       (SELECT round((a.gmv - b.gmv) / b.gmv, 4) FROM mois a JOIN mois b ON b.m = a.m - interval '1 year' WHERE a.m = '2018-05-01')
UNION ALL SELECT '15 GMV YTD à fin juin 2018 (mesure GMV YTD, mois 2018-06)',
       (SELECT sum(price) FROM v WHERE d >= '2018-01-01' AND d <= '2018-06-30')::numeric(14,2)
UNION ALL SELECT '16 GMV glissant 12 mois à fin août 2018 (sept. 2017 à août 2018)',
       (SELECT sum(price) FROM v WHERE d >= '2017-09-01' AND d <= '2018-08-31')::numeric(14,2)
UNION ALL SELECT '17 GMV par date limite d''expédition, année 2017',
       (SELECT sum(i.price) FROM clean_final.order_items i
         WHERE i.shipping_limit_date >= '2017-01-01' AND i.shipping_limit_date < '2018-01-01')::numeric(14,2)
UNION ALL SELECT '18 Commandes par date de livraison, année 2017',
       (SELECT count(*) FROM clean_final.orders
         WHERE order_delivered_customer_date >= '2017-01-01' AND order_delivered_customer_date < '2018-01-01')
UNION ALL SELECT '19 Rang 1 par GMV : catégorie ' || (SELECT categorie FROM cat ORDER BY gmv DESC LIMIT 1),
       (SELECT gmv FROM cat ORDER BY gmv DESC LIMIT 1)::numeric(14,2)
UNION ALL SELECT '20 Part du GMV de la catégorie rang 1 (mesure Part du GMV (sélection), sans autre filtre)',
       (SELECT round(max(gmv) / sum(gmv), 4) FROM cat)
UNION ALL SELECT '21 GMV moyen par client acheteur (mesure GMV moyen par client)',
       (SELECT (sum(i.price) / count(DISTINCT c.customer_unique_id))::numeric(14,2)
          FROM clean_final.order_items i
          JOIN clean_final.orders o USING (order_id)
          JOIN clean_final.customers c USING (customer_id))
UNION ALL SELECT '22 Score moyen des évaluations (mesure Score moyen)', (SELECT round(avg(review_score), 4) FROM clean_final.reviews)
UNION ALL SELECT '23 Scénario +10 % commandes, -5 % panier : GMV scénario attendu',
       (SELECT (sum(price) * 1.10 * 0.95)::numeric(14,2) FROM v)
ORDER BY 1;

-- Classement des 10 premières catégories (comparer à Rang catégorie et GMV Top N catégories, Top N = 10)
SELECT rank() OVER (ORDER BY gmv DESC) AS rang, categorie, gmv::numeric(14,2) AS gmv
FROM (
    SELECT coalesce(t.product_category_name_english, 'not_specified') AS categorie, sum(i.price) AS gmv
    FROM clean_final.order_items i
    JOIN clean_final.products p USING (product_id)
    LEFT JOIN clean_final.translation t ON t.product_category_name = p.product_category_name
    GROUP BY 1
) c
ORDER BY rang
LIMIT 10;
