-- Q27 - Chargement des 4 faits depuis clean_final (rejouable : TRUNCATE puis INSERT, dans la même transaction)
-- Règle générale : clé de dimension introuvable ou date NULL -> -1 (membre « inconnu »)

TRUNCATE dw.fact_ventes, dw.fact_commandes, dw.fact_paiements, dw.fact_evaluations;

-- ============================ fact_ventes : un article ============================
INSERT INTO dw.fact_ventes (order_id, order_item_id, date_achat_key, date_limite_exped_key, client_key,
                            vendeur_key, produit_key, geographie_client_key, geographie_vendeur_key, statut_key,
                            price, freight_value, total_ligne, quantite)
SELECT i.order_id,
       i.order_item_id,
       coalesce(to_char(o.order_purchase_timestamp, 'YYYYMMDD')::int, -1),
       coalesce(to_char(i.shipping_limit_date, 'YYYYMMDD')::int, -1),
       coalesce(dc.client_key, -1),
       coalesce(dv.vendeur_key, -1),
       coalesce(dp.produit_key, -1),
       coalesce(gc.geographie_key, -1),
       coalesce(gv.geographie_key, -1),
       coalesce(ds.statut_key, -1),
       i.price,
       i.freight_value,
       i.price + i.freight_value,
       1
FROM clean_final.order_items i
JOIN clean_final.orders o           ON o.order_id = i.order_id
LEFT JOIN clean_final.customers c   ON c.customer_id = o.customer_id
LEFT JOIN clean_final.sellers s     ON s.seller_id = i.seller_id
LEFT JOIN dw.dim_client dc          ON dc.customer_unique_id = c.customer_unique_id
LEFT JOIN dw.dim_vendeur dv         ON dv.seller_id = i.seller_id
LEFT JOIN dw.dim_produit dp         ON dp.product_id = i.product_id
LEFT JOIN dw.dim_geographie gc      ON gc.code_postal = c.customer_zip_code_prefix
LEFT JOIN dw.dim_geographie gv      ON gv.code_postal = s.seller_zip_code_prefix
LEFT JOIN dw.dim_statut_commande ds ON ds.order_status = o.order_status;

-- ============================ fact_commandes : une commande ============================
-- Les articles sont agrégés AVANT la jointure : sinon gmv et transport seraient dupliqués.
INSERT INTO dw.fact_commandes (order_id, date_achat_key, date_approbation_key, date_transporteur_key,
                               date_livraison_key, date_estimee_key, client_key, geographie_client_key, statut_key,
                               achat_ts, livraison_ts, estimee_ts, nb_commandes, nb_articles, gmv, transport,
                               delai_livraison_jours, retard_jours, livree_a_temps,
                               dq_sans_article, dq_ecart_paiement, dq_livree_sans_date,
                               dq_date_sans_livraison, dq_chronologie_incoherente)
WITH a AS (
    SELECT order_id, count(*) AS nb_articles, sum(price) AS gmv, sum(freight_value) AS transport
    FROM clean_final.order_items
    GROUP BY order_id
)
SELECT o.order_id,
       coalesce(to_char(o.order_purchase_timestamp, 'YYYYMMDD')::int, -1),
       coalesce(to_char(o.order_approved_at, 'YYYYMMDD')::int, -1),
       coalesce(to_char(o.order_delivered_carrier_date, 'YYYYMMDD')::int, -1),
       coalesce(to_char(o.order_delivered_customer_date, 'YYYYMMDD')::int, -1),
       coalesce(to_char(o.order_estimated_delivery_date, 'YYYYMMDD')::int, -1),
       coalesce(dc.client_key, -1),
       coalesce(gc.geographie_key, -1),
       coalesce(ds.statut_key, -1),
       o.order_purchase_timestamp,
       o.order_delivered_customer_date,
       o.order_estimated_delivery_date,
       1,
       coalesce(a.nb_articles, 0),
       coalesce(a.gmv, 0),
       coalesce(a.transport, 0),
       -- délais : NULL (jamais 0) si la commande n'a pas de date de livraison
       CASE WHEN o.order_delivered_customer_date IS NOT NULL
            THEN round(extract(epoch FROM o.order_delivered_customer_date - o.order_purchase_timestamp) / 86400.0, 2) END,
       CASE WHEN o.order_delivered_customer_date IS NOT NULL
            THEN greatest(0, o.order_delivered_customer_date::date - o.order_estimated_delivery_date::date) END,
       CASE WHEN o.order_delivered_customer_date IS NOT NULL
            THEN (o.order_delivered_customer_date::date <= o.order_estimated_delivery_date::date)::int END,
       o.dq_sans_article, o.dq_ecart_paiement, o.dq_livree_sans_date,
       o.dq_date_sans_livraison, o.dq_chronologie_incoherente
FROM clean_final.orders o
LEFT JOIN a                          ON a.order_id = o.order_id
LEFT JOIN clean_final.customers c    ON c.customer_id = o.customer_id
LEFT JOIN dw.dim_client dc           ON dc.customer_unique_id = c.customer_unique_id
LEFT JOIN dw.dim_geographie gc       ON gc.code_postal = c.customer_zip_code_prefix
LEFT JOIN dw.dim_statut_commande ds  ON ds.order_status = o.order_status;

-- ============================ fact_paiements : une séquence de paiement ============================
INSERT INTO dw.fact_paiements (order_id, payment_sequential, date_achat_key, client_key, statut_key,
                               moyen_paiement_key, payment_value, payment_installments,
                               dq_sequence_discontinue, dq_installments_corrigees)
SELECT p.order_id,
       p.payment_sequential,
       coalesce(to_char(o.order_purchase_timestamp, 'YYYYMMDD')::int, -1),
       coalesce(dc.client_key, -1),
       coalesce(ds.statut_key, -1),
       coalesce(dm.moyen_paiement_key, -1),
       p.payment_value,
       p.payment_installments,
       p.dq_sequence_discontinue,
       p.dq_installments_corrigees
FROM clean_final.payments p
LEFT JOIN clean_final.orders o       ON o.order_id = p.order_id
LEFT JOIN clean_final.customers c    ON c.customer_id = o.customer_id
LEFT JOIN dw.dim_client dc           ON dc.customer_unique_id = c.customer_unique_id
LEFT JOIN dw.dim_statut_commande ds  ON ds.order_status = o.order_status
LEFT JOIN dw.dim_moyen_paiement dm   ON dm.payment_type = p.payment_type;

-- ============================ fact_evaluations : une évaluation ============================
INSERT INTO dw.fact_evaluations (review_id, order_id, date_creation_key, date_reponse_key, client_key,
                                 geographie_client_key, statut_key, nb_evaluations, review_score, est_negative,
                                 delai_reponse_heures, is_latest_review_of_order, dq_avant_achat)
SELECT r.review_id,
       r.order_id,
       coalesce(to_char(r.review_creation_date, 'YYYYMMDD')::int, -1),
       coalesce(to_char(r.review_answer_timestamp, 'YYYYMMDD')::int, -1),
       coalesce(dc.client_key, -1),
       coalesce(gc.geographie_key, -1),
       coalesce(ds.statut_key, -1),
       1,
       r.review_score,
       (r.review_score <= 2)::int,
       round(extract(epoch FROM r.review_answer_timestamp - r.review_creation_date) / 3600.0, 2),
       r.is_latest_review_of_order,
       r.dq_avant_achat
FROM clean_final.reviews r
LEFT JOIN clean_final.orders o       ON o.order_id = r.order_id
LEFT JOIN clean_final.customers c    ON c.customer_id = o.customer_id
LEFT JOIN dw.dim_client dc           ON dc.customer_unique_id = c.customer_unique_id
LEFT JOIN dw.dim_geographie gc       ON gc.code_postal = c.customer_zip_code_prefix
LEFT JOIN dw.dim_statut_commande ds  ON ds.order_status = o.order_status;
