-- Q14 - Zone de staging : mêmes tables que la partie 2 (colonnes en TEXT, aucune transformation)
CREATE SCHEMA IF NOT EXISTS staging;

CREATE TABLE IF NOT EXISTS staging.customers (
    customer_id text,
    customer_unique_id text,
    customer_zip_code_prefix text,
    customer_city text,
    customer_state text,
    _source_file text,
    _loaded_at text,
    _row_num bigint
);

CREATE TABLE IF NOT EXISTS staging.geolocation (
    geolocation_zip_code_prefix text,
    geolocation_lat text,
    geolocation_lng text,
    geolocation_city text,
    geolocation_state text,
    _source_file text,
    _loaded_at text,
    _row_num bigint
);

CREATE TABLE IF NOT EXISTS staging.order_items (
    order_id text,
    order_item_id text,
    product_id text,
    seller_id text,
    shipping_limit_date text,
    price text,
    freight_value text,
    _source_file text,
    _loaded_at text,
    _row_num bigint
);

CREATE TABLE IF NOT EXISTS staging.payments (
    order_id text,
    payment_sequential text,
    payment_type text,
    payment_installments text,
    payment_value text,
    _source_file text,
    _loaded_at text,
    _row_num bigint
);

CREATE TABLE IF NOT EXISTS staging.reviews (
    review_id text,
    order_id text,
    review_score text,
    review_comment_title text,
    review_comment_message text,
    review_creation_date text,
    review_answer_timestamp text,
    _source_file text,
    _loaded_at text,
    _row_num bigint
);

CREATE TABLE IF NOT EXISTS staging.orders (
    order_id text,
    customer_id text,
    order_status text,
    order_purchase_timestamp text,
    order_approved_at text,
    order_delivered_carrier_date text,
    order_delivered_customer_date text,
    order_estimated_delivery_date text,
    _source_file text,
    _loaded_at text,
    _row_num bigint
);

CREATE TABLE IF NOT EXISTS staging.products (
    product_id text,
    product_category_name text,
    product_name_lenght text,
    product_description_lenght text,
    product_photos_qty text,
    product_weight_g text,
    product_length_cm text,
    product_height_cm text,
    product_width_cm text,
    _source_file text,
    _loaded_at text,
    _row_num bigint
);

CREATE TABLE IF NOT EXISTS staging.sellers (
    seller_id text,
    seller_zip_code_prefix text,
    seller_city text,
    seller_state text,
    _source_file text,
    _loaded_at text,
    _row_num bigint
);

CREATE TABLE IF NOT EXISTS staging.translation (
    product_category_name text,
    product_category_name_english text,
    _source_file text,
    _loaded_at text,
    _row_num bigint
);

-- Journal d'ingestion (volumes, erreurs, durées)
CREATE SCHEMA IF NOT EXISTS ctl;
CREATE TABLE IF NOT EXISTS ctl.file_ingestion (
    ingestion_id bigserial PRIMARY KEY,
    batch_id     text NOT NULL,
    table_name   text NOT NULL,
    file_name    text NOT NULL,
    file_sha256  text,
    rows_file    bigint,
    rows_loaded  bigint,
    status       text NOT NULL CHECK (status IN ('OK','INCHANGE','ERREUR')),
    error        text,
    duration_s   numeric(10,2),
    logged_at    timestamptz NOT NULL DEFAULT now()
);

-- Journal du pipeline : une ligne par table transformée, par étape et par exécution
CREATE TABLE IF NOT EXISTS ctl.journal (
    journal_id     bigserial PRIMARY KEY,
    batch_id       text NOT NULL,
    etape          text NOT NULL,      -- ingestion, transformation, pipeline
    table_name     text,               -- NULL = total de l'étape
    lignes_entree  bigint,
    lignes_sortie  bigint,
    status         text NOT NULL CHECK (status IN ('OK','ERREUR','IGNORE')),
    error          text,
    duration_s     numeric(10,2),
    logged_at      timestamptz NOT NULL DEFAULT now()
);

-- Watermark : les commandes achetées avant cette date sont déjà chargées dans clean_final
CREATE TABLE IF NOT EXISTS ctl.watermark (
    pipeline   text PRIMARY KEY,
    borne      date NOT NULL,
    batch_id   text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
