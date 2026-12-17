-- Q15 - Transformations staging -> clean_final (règles métiers : voir regles_metier.md)
CREATE SCHEMA IF NOT EXISTS clean_final;

-- R01 : valeur sans espaces autour, chaîne vide = NULL
CREATE OR REPLACE FUNCTION clean_final.txt(s text) RETURNS text LANGUAGE sql IMMUTABLE AS
$$ SELECT nullif(btrim(s, E' \t\r\n'), '') $$;

-- R02 : ville en minuscules, sans accents ni ponctuation parasite, espaces uniques
CREATE OR REPLACE FUNCTION clean_final.norm_text(s text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
SELECT nullif(btrim(regexp_replace(regexp_replace(regexp_replace(
    normalize(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(lower(btrim(s, E' \t\r\n')), 'ã£', 'a'), 'ã¡', 'a'), 'ã¢', 'a'), 'ã©', 'e'), 'ãª', 'e'), E'ã\u00ad', 'i'), 'ã³', 'o'), 'ã´', 'o'), 'ãµ', 'o'), 'ãº', 'u'), 'ã§', 'c'), 'ã¼', 'u'), NFKD),
    '[\u0300-\u036f]', '', 'g'),
    '[^a-z0-9'' \-]', ' ', 'g'),
    '\s+', ' ', 'g')), '')
$$;

DROP TABLE IF EXISTS clean_final.geolocation, clean_final.customers, clean_final.sellers, clean_final.translation,
    clean_final.products, clean_final.orders, clean_final.order_items, clean_final.payments, clean_final.reviews;

-- Une valeur peut-elle être convertie dans le type attendu ? (vide = oui)
CREATE OR REPLACE FUNCTION clean_final.valide(v text, type_attendu text) RETURNS boolean LANGUAGE plpgsql STABLE AS $$
BEGIN
    v := clean_final.txt(v);
    IF v IS NULL THEN RETURN true; END IF;
    CASE type_attendu
        WHEN 'int' THEN PERFORM v::int;
        WHEN 'numeric' THEN PERFORM v::numeric;
        WHEN 'float8' THEN PERFORM v::float8;
        WHEN 'timestamp' THEN PERFORM v::timestamp;
    END CASE;
    RETURN true;
EXCEPTION WHEN data_exception THEN
    RETURN false;
END $$;

-- Lignes écartées : état de la dernière exécution, avec la ligne d'origine complète
DROP TABLE IF EXISTS clean_final.rejets;
CREATE TABLE clean_final.rejets (
    table_name text NOT NULL,
    row_num    bigint,
    regle      text NOT NULL,
    motif      text NOT NULL,
    ligne      jsonb NOT NULL,
    rejected_at timestamptz NOT NULL DEFAULT now()
);

-- R00 : valeur illisible (date ou nombre) -> ligne rejetée ; les autres passent par les tables tmp_

INSERT INTO clean_final.rejets (table_name, row_num, regle, motif, ligne)
SELECT 'geolocation', s._row_num, 'R00', 'format de date ou de nombre invalide', to_jsonb(s)
FROM staging.geolocation s
WHERE NOT (clean_final.valide(s.geolocation_lat, 'float8')
     AND clean_final.valide(s.geolocation_lng, 'float8'));

CREATE TEMP TABLE tmp_geolocation ON COMMIT DROP AS
SELECT * FROM staging.geolocation s
WHERE NOT EXISTS (SELECT 1 FROM clean_final.rejets r WHERE r.table_name = 'geolocation' AND r.row_num = s._row_num);

INSERT INTO clean_final.rejets (table_name, row_num, regle, motif, ligne)
SELECT 'order_items', s._row_num, 'R00', 'format de date ou de nombre invalide', to_jsonb(s)
FROM staging.order_items s
WHERE NOT (clean_final.valide(s.order_item_id, 'int')
     AND clean_final.valide(s.shipping_limit_date, 'timestamp')
     AND clean_final.valide(s.price, 'numeric')
     AND clean_final.valide(s.freight_value, 'numeric'));

CREATE TEMP TABLE tmp_order_items ON COMMIT DROP AS
SELECT * FROM staging.order_items s
WHERE NOT EXISTS (SELECT 1 FROM clean_final.rejets r WHERE r.table_name = 'order_items' AND r.row_num = s._row_num);

INSERT INTO clean_final.rejets (table_name, row_num, regle, motif, ligne)
SELECT 'payments', s._row_num, 'R00', 'format de date ou de nombre invalide', to_jsonb(s)
FROM staging.payments s
WHERE NOT (clean_final.valide(s.payment_sequential, 'int')
     AND clean_final.valide(s.payment_installments, 'int')
     AND clean_final.valide(s.payment_value, 'numeric'));

CREATE TEMP TABLE tmp_payments ON COMMIT DROP AS
SELECT * FROM staging.payments s
WHERE NOT EXISTS (SELECT 1 FROM clean_final.rejets r WHERE r.table_name = 'payments' AND r.row_num = s._row_num);

INSERT INTO clean_final.rejets (table_name, row_num, regle, motif, ligne)
SELECT 'reviews', s._row_num, 'R00', 'format de date ou de nombre invalide', to_jsonb(s)
FROM staging.reviews s
WHERE NOT (clean_final.valide(s.review_score, 'int')
     AND clean_final.valide(s.review_creation_date, 'timestamp')
     AND clean_final.valide(s.review_answer_timestamp, 'timestamp'));

CREATE TEMP TABLE tmp_reviews ON COMMIT DROP AS
SELECT * FROM staging.reviews s
WHERE NOT EXISTS (SELECT 1 FROM clean_final.rejets r WHERE r.table_name = 'reviews' AND r.row_num = s._row_num);

INSERT INTO clean_final.rejets (table_name, row_num, regle, motif, ligne)
SELECT 'orders', s._row_num, 'R00', 'format de date ou de nombre invalide', to_jsonb(s)
FROM staging.orders s
WHERE NOT (clean_final.valide(s.order_purchase_timestamp, 'timestamp')
     AND clean_final.valide(s.order_approved_at, 'timestamp')
     AND clean_final.valide(s.order_delivered_carrier_date, 'timestamp')
     AND clean_final.valide(s.order_delivered_customer_date, 'timestamp')
     AND clean_final.valide(s.order_estimated_delivery_date, 'timestamp'));

CREATE TEMP TABLE tmp_orders ON COMMIT DROP AS
SELECT * FROM staging.orders s
WHERE NOT EXISTS (SELECT 1 FROM clean_final.rejets r WHERE r.table_name = 'orders' AND r.row_num = s._row_num);

INSERT INTO clean_final.rejets (table_name, row_num, regle, motif, ligne)
SELECT 'products', s._row_num, 'R00', 'format de date ou de nombre invalide', to_jsonb(s)
FROM staging.products s
WHERE NOT (clean_final.valide(s.product_name_lenght, 'numeric')
     AND clean_final.valide(s.product_description_lenght, 'numeric')
     AND clean_final.valide(s.product_photos_qty, 'numeric')
     AND clean_final.valide(s.product_weight_g, 'numeric')
     AND clean_final.valide(s.product_length_cm, 'numeric')
     AND clean_final.valide(s.product_height_cm, 'numeric')
     AND clean_final.valide(s.product_width_cm, 'numeric'));

CREATE TEMP TABLE tmp_products ON COMMIT DROP AS
SELECT * FROM staging.products s
WHERE NOT EXISTS (SELECT 1 FROM clean_final.rejets r WHERE r.table_name = 'products' AND r.row_num = s._row_num);

-- R03 : points GPS hors du Brésil
INSERT INTO clean_final.rejets (table_name, row_num, regle, motif, ligne)
SELECT 'geolocation', s._row_num, 'R03', 'coordonnées hors du Brésil', to_jsonb(s)
FROM tmp_geolocation s
WHERE NOT coalesce(clean_final.txt(geolocation_lat)::float8 BETWEEN -34 AND 6
               AND clean_final.txt(geolocation_lng)::float8 BETWEEN -74 AND -34, false);

-- R08 : paiements invalides
INSERT INTO clean_final.rejets (table_name, row_num, regle, motif, ligne)
SELECT 'payments', s._row_num, 'R08', 'moyen de paiement inconnu ou montant <= 0', to_jsonb(s)
FROM tmp_payments s
WHERE NOT coalesce(lower(clean_final.txt(payment_type)) IN ('credit_card', 'boleto', 'voucher', 'debit_card')
               AND clean_final.txt(payment_value)::numeric(12,2) > 0, false);

-- R11 : anciennes versions d'une évaluation (même ordre de tri que la table reviews)
INSERT INTO clean_final.rejets (table_name, row_num, regle, motif, ligne)
SELECT 'reviews', s._row_num, 'R11', 'doublon review_id (ancienne version)', to_jsonb(s)
FROM tmp_reviews s
JOIN (SELECT _row_num, row_number() OVER (PARTITION BY clean_final.txt(review_id)
             ORDER BY clean_final.txt(review_answer_timestamp)::timestamp DESC, _row_num DESC) AS rang
      FROM tmp_reviews) d ON d._row_num = s._row_num
WHERE d.rang > 1;

-- R03, R04 : points GPS du Brésil seulement, puis une ligne par préfixe postal
CREATE TABLE clean_final.geolocation AS
WITH g AS (
    SELECT lpad(clean_final.txt(geolocation_zip_code_prefix), 5, '0') AS zip,
           clean_final.txt(geolocation_lat)::float8 AS lat,
           clean_final.txt(geolocation_lng)::float8 AS lng,
           clean_final.norm_text(geolocation_city) AS city,
           upper(clean_final.txt(geolocation_state)) AS state
    FROM tmp_geolocation
)
SELECT zip AS geolocation_zip_code_prefix,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY lat) AS geolocation_lat,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY lng) AS geolocation_lng,
       mode() WITHIN GROUP (ORDER BY city COLLATE "C") AS geolocation_city,
       mode() WITHIN GROUP (ORDER BY state COLLATE "C") AS geolocation_state,
       count(*)::int AS nb_points
FROM g
WHERE lat BETWEEN -34 AND 6 AND lng BETWEEN -74 AND -34
GROUP BY zip;

-- R02, R05 : clients et vendeurs
CREATE TABLE clean_final.customers AS
SELECT clean_final.txt(customer_id) AS customer_id,
       clean_final.txt(customer_unique_id) AS customer_unique_id,
       lpad(clean_final.txt(customer_zip_code_prefix), 5, '0') AS customer_zip_code_prefix,
       clean_final.norm_text(customer_city) AS customer_city,
       upper(clean_final.txt(customer_state)) AS customer_state
FROM staging.customers;

CREATE TABLE clean_final.sellers AS
SELECT clean_final.txt(seller_id) AS seller_id,
       lpad(clean_final.txt(seller_zip_code_prefix), 5, '0') AS seller_zip_code_prefix,
       clean_final.norm_text(seller_city) AS seller_city,
       upper(clean_final.txt(seller_state)) AS seller_state
FROM staging.sellers;

-- R06 : traductions manquantes ajoutées
CREATE TABLE clean_final.translation AS
SELECT lower(clean_final.txt(product_category_name)) AS product_category_name,
       clean_final.txt(product_category_name_english) AS product_category_name_english
FROM staging.translation;

INSERT INTO clean_final.translation
SELECT v.pt, v.en FROM (VALUES
    ('pc_gamer', 'pc_gamer'),
    ('portateis_cozinha_e_preparadores_de_alimentos', 'portable_kitchen_food_preparers'),
    ('non_renseigne', 'not_specified')) AS v(pt, en)
WHERE NOT EXISTS (SELECT 1 FROM clean_final.translation t WHERE t.product_category_name = v.pt);

-- R07 : catégorie absente = non_renseigne ; orthographe « lenght » corrigée
CREATE TABLE clean_final.products AS
SELECT clean_final.txt(product_id) AS product_id,
       coalesce(lower(clean_final.txt(product_category_name)), 'non_renseigne') AS product_category_name,
       clean_final.txt(product_name_lenght)::numeric AS product_name_length,
       clean_final.txt(product_description_lenght)::numeric AS product_description_length,
       clean_final.txt(product_photos_qty)::numeric AS product_photos_qty,
       clean_final.txt(product_weight_g)::numeric AS product_weight_g,
       clean_final.txt(product_length_cm)::numeric AS product_length_cm,
       clean_final.txt(product_height_cm)::numeric AS product_height_cm,
       clean_final.txt(product_width_cm)::numeric AS product_width_cm
FROM tmp_products;

CREATE TABLE clean_final.order_items AS
SELECT clean_final.txt(order_id) AS order_id,
       clean_final.txt(order_item_id)::int AS order_item_id,
       clean_final.txt(product_id) AS product_id,
       clean_final.txt(seller_id) AS seller_id,
       clean_final.txt(shipping_limit_date)::timestamp AS shipping_limit_date,
       clean_final.txt(price)::numeric(12,2) AS price,
       clean_final.txt(freight_value)::numeric(12,2) AS freight_value
FROM tmp_order_items;

-- R08, R09, R10 : paiements valides, mensualités >= 1, séquences incomplètes signalées
CREATE TABLE clean_final.payments AS
WITH p AS (
    SELECT clean_final.txt(order_id) AS order_id,
           clean_final.txt(payment_sequential)::int AS payment_sequential,
           lower(clean_final.txt(payment_type)) AS payment_type,
           clean_final.txt(payment_installments)::int AS payment_installments,
           clean_final.txt(payment_value)::numeric(12,2) AS payment_value
    FROM tmp_payments
), seq AS (
    SELECT order_id, (count(*) <> max(payment_sequential))::int AS discontinue FROM p GROUP BY order_id
)
SELECT p.order_id, p.payment_sequential, p.payment_type,
       greatest(p.payment_installments, 1) AS payment_installments,
       p.payment_value,
       (p.payment_installments < 1)::int AS dq_installments_corrigees,
       seq.discontinue AS dq_sequence_discontinue
FROM p JOIN seq USING (order_id)
WHERE p.payment_type IN ('credit_card', 'boleto', 'voucher', 'debit_card') AND p.payment_value > 0;

-- R14 à R17 : commandes conservées, anomalies signalées
CREATE TABLE clean_final.orders AS
WITH o AS (
    SELECT clean_final.txt(order_id) AS order_id,
           clean_final.txt(customer_id) AS customer_id,
           lower(clean_final.txt(order_status)) AS order_status,
           clean_final.txt(order_purchase_timestamp)::timestamp AS order_purchase_timestamp,
           clean_final.txt(order_approved_at)::timestamp AS order_approved_at,
           clean_final.txt(order_delivered_carrier_date)::timestamp AS order_delivered_carrier_date,
           clean_final.txt(order_delivered_customer_date)::timestamp AS order_delivered_customer_date,
           clean_final.txt(order_estimated_delivery_date)::timestamp AS order_estimated_delivery_date
    FROM tmp_orders
), items AS (
    SELECT order_id, sum(price + freight_value) AS total FROM clean_final.order_items GROUP BY order_id
), pay AS (
    SELECT order_id, sum(payment_value) AS total FROM clean_final.payments GROUP BY order_id
)
SELECT o.*,
       coalesce(order_approved_at < order_purchase_timestamp
             OR order_delivered_carrier_date < order_purchase_timestamp
             OR order_delivered_carrier_date < order_approved_at
             OR order_delivered_customer_date < order_delivered_carrier_date
             OR order_delivered_customer_date < order_purchase_timestamp
             OR order_estimated_delivery_date < order_purchase_timestamp, false)::int AS dq_chronologie_incoherente,
       (order_status = 'delivered' AND order_delivered_customer_date IS NULL)::int AS dq_livree_sans_date,
       (order_status <> 'delivered' AND order_delivered_customer_date IS NOT NULL)::int AS dq_date_sans_livraison,
       (items.order_id IS NULL)::int AS dq_sans_article,
       coalesce(abs(pay.total - items.total) > 0.01, false)::int AS dq_ecart_paiement
FROM o
LEFT JOIN items USING (order_id)
LEFT JOIN pay USING (order_id);

-- R11, R12, R13 : une ligne par review_id (réponse la plus récente)
CREATE TABLE clean_final.reviews AS
WITH r AS (
    SELECT clean_final.txt(review_id) AS review_id,
           clean_final.txt(order_id) AS order_id,
           clean_final.txt(review_score)::int AS review_score,
           clean_final.txt(review_comment_title) AS review_comment_title,
           clean_final.txt(review_comment_message) AS review_comment_message,
           clean_final.txt(review_creation_date)::timestamp AS review_creation_date,
           clean_final.txt(review_answer_timestamp)::timestamp AS review_answer_timestamp,
           _row_num
    FROM tmp_reviews
), latest AS (
    SELECT DISTINCT ON (review_id) * FROM r
    ORDER BY review_id, review_answer_timestamp DESC, _row_num DESC
)
SELECT l.review_id, l.order_id, l.review_score, l.review_comment_title, l.review_comment_message,
       l.review_creation_date, l.review_answer_timestamp,
       (row_number() OVER (PARTITION BY l.order_id
            ORDER BY l.review_answer_timestamp DESC, l.review_id COLLATE "C" DESC) = 1)::int AS is_latest_review_of_order,
       coalesce(l.review_creation_date < o.order_purchase_timestamp, false)::int AS dq_avant_achat
FROM latest l
LEFT JOIN clean_final.orders o USING (order_id);

-- Clés primaires : le chargement échoue si une règle d'unicité n'est pas respectée
ALTER TABLE clean_final.geolocation ADD PRIMARY KEY (geolocation_zip_code_prefix);
ALTER TABLE clean_final.customers   ADD PRIMARY KEY (customer_id);
ALTER TABLE clean_final.sellers     ADD PRIMARY KEY (seller_id);
ALTER TABLE clean_final.translation ADD PRIMARY KEY (product_category_name);
ALTER TABLE clean_final.products    ADD PRIMARY KEY (product_id);
ALTER TABLE clean_final.orders      ADD PRIMARY KEY (order_id);
ALTER TABLE clean_final.order_items ADD PRIMARY KEY (order_id, order_item_id);
ALTER TABLE clean_final.payments    ADD PRIMARY KEY (order_id, payment_sequential);
ALTER TABLE clean_final.reviews     ADD PRIMARY KEY (review_id);
