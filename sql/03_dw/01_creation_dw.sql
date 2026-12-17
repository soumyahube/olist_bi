-- Q23 - Data Warehouse : constellation de faits (schéma dw). Rejouable sans erreur.
CREATE SCHEMA IF NOT EXISTS dw;

-- ============================ DIMENSIONS ============================

-- dim_date : structure ici, remplissage en Q24
CREATE TABLE IF NOT EXISTS dw.dim_date (
    date_key             int PRIMARY KEY,          -- AAAAMMJJ, -1 = inconnue
    date_complete        date UNIQUE,
    annee                smallint,
    trimestre            smallint,
    mois                 smallint,
    libelle_mois         text,
    annee_mois           text,
    semaine_iso          smallint,
    jour_semaine         smallint,
    libelle_jour         text,
    est_weekend          boolean,
    est_ferie            boolean,
    est_periode_complete boolean
);

CREATE TABLE IF NOT EXISTS dw.dim_client (         -- une personne, Type 1
    client_key         int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_unique_id text NOT NULL UNIQUE,
    code_postal        text,
    ville              text,
    etat               text
);

CREATE TABLE IF NOT EXISTS dw.dim_vendeur (
    vendeur_key int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    seller_id   text NOT NULL UNIQUE,
    code_postal text,
    ville       text,
    etat        text
);

CREATE TABLE IF NOT EXISTS dw.dim_produit (
    produit_key         int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id          text NOT NULL UNIQUE,
    categorie_pt        text,
    categorie_en        text,
    poids_g             numeric,
    longueur_cm         numeric,
    hauteur_cm          numeric,
    largeur_cm          numeric,
    nb_photos           numeric
);

CREATE TABLE IF NOT EXISTS dw.dim_geographie (     -- une ligne par préfixe postal
    geographie_key int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code_postal    text NOT NULL UNIQUE,
    latitude       float8,
    longitude      float8,
    ville          text,
    etat           text,
    nb_points      int
);

CREATE TABLE IF NOT EXISTS dw.dim_statut_commande (
    statut_key     int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_status   text NOT NULL UNIQUE,
    libelle        text,
    est_exclu_gmv  boolean NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS dw.dim_moyen_paiement (
    moyen_paiement_key int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    payment_type       text NOT NULL UNIQUE,
    libelle            text
);

-- Membres « inconnu » (clé -1)
INSERT INTO dw.dim_date (date_key, libelle_mois, libelle_jour)
VALUES (-1, 'inconnu', 'inconnu') ON CONFLICT (date_key) DO NOTHING;

INSERT INTO dw.dim_client (client_key, customer_unique_id, ville, etat)
OVERRIDING SYSTEM VALUE VALUES (-1, 'inconnu', 'inconnu', 'XX') ON CONFLICT (client_key) DO NOTHING;

INSERT INTO dw.dim_vendeur (vendeur_key, seller_id, ville, etat)
OVERRIDING SYSTEM VALUE VALUES (-1, 'inconnu', 'inconnu', 'XX') ON CONFLICT (vendeur_key) DO NOTHING;

INSERT INTO dw.dim_produit (produit_key, product_id, categorie_pt, categorie_en)
OVERRIDING SYSTEM VALUE VALUES (-1, 'inconnu', 'non_renseigne', 'not_specified') ON CONFLICT (produit_key) DO NOTHING;

INSERT INTO dw.dim_geographie (geographie_key, code_postal, ville, etat)
OVERRIDING SYSTEM VALUE VALUES (-1, 'inconnu', 'inconnu', 'XX') ON CONFLICT (geographie_key) DO NOTHING;

INSERT INTO dw.dim_statut_commande (statut_key, order_status, libelle)
OVERRIDING SYSTEM VALUE VALUES (-1, 'inconnu', 'inconnu') ON CONFLICT (statut_key) DO NOTHING;

INSERT INTO dw.dim_moyen_paiement (moyen_paiement_key, payment_type, libelle)
OVERRIDING SYSTEM VALUE VALUES (-1, 'inconnu', 'inconnu') ON CONFLICT (moyen_paiement_key) DO NOTHING;

-- ============================ FAITS ============================

CREATE TABLE IF NOT EXISTS dw.fact_ventes (        -- grain : un article d'une commande
    order_id                 text NOT NULL,        -- dimension dégénérée
    order_item_id            int  NOT NULL,        -- dimension dégénérée
    date_achat_key           int NOT NULL REFERENCES dw.dim_date (date_key),
    date_limite_exped_key    int NOT NULL REFERENCES dw.dim_date (date_key),
    client_key               int NOT NULL REFERENCES dw.dim_client (client_key),
    vendeur_key              int NOT NULL REFERENCES dw.dim_vendeur (vendeur_key),
    produit_key              int NOT NULL REFERENCES dw.dim_produit (produit_key),
    geographie_client_key    int NOT NULL REFERENCES dw.dim_geographie (geographie_key),
    geographie_vendeur_key   int NOT NULL REFERENCES dw.dim_geographie (geographie_key),
    statut_key               int NOT NULL REFERENCES dw.dim_statut_commande (statut_key),
    price                    numeric(12,2) NOT NULL,
    freight_value            numeric(12,2) NOT NULL,
    total_ligne              numeric(12,2) NOT NULL,
    quantite                 smallint NOT NULL DEFAULT 1,
    PRIMARY KEY (order_id, order_item_id)
);

CREATE TABLE IF NOT EXISTS dw.fact_commandes (     -- grain : une commande
    order_id                 text PRIMARY KEY,     -- dimension dégénérée
    date_achat_key           int NOT NULL REFERENCES dw.dim_date (date_key),
    date_approbation_key     int NOT NULL REFERENCES dw.dim_date (date_key),
    date_transporteur_key    int NOT NULL REFERENCES dw.dim_date (date_key),
    date_livraison_key       int NOT NULL REFERENCES dw.dim_date (date_key),
    date_estimee_key         int NOT NULL REFERENCES dw.dim_date (date_key),
    client_key               int NOT NULL REFERENCES dw.dim_client (client_key),
    geographie_client_key    int NOT NULL REFERENCES dw.dim_geographie (geographie_key),
    statut_key               int NOT NULL REFERENCES dw.dim_statut_commande (statut_key),
    achat_ts                 timestamp,
    livraison_ts             timestamp,
    estimee_ts               timestamp,
    nb_commandes             smallint NOT NULL DEFAULT 1,
    nb_articles              int NOT NULL DEFAULT 0,
    gmv                      numeric(12,2) NOT NULL DEFAULT 0,
    transport                numeric(12,2) NOT NULL DEFAULT 0,
    delai_livraison_jours    numeric(8,2),         -- non additive, NULL si non livrée
    retard_jours             numeric(8,2),         -- non additive
    livree_a_temps           smallint,             -- NULL si non livrée
    dq_sans_article          smallint NOT NULL DEFAULT 0,
    dq_ecart_paiement        smallint NOT NULL DEFAULT 0,
    dq_livree_sans_date      smallint NOT NULL DEFAULT 0,
    dq_date_sans_livraison   smallint NOT NULL DEFAULT 0,
    dq_chronologie_incoherente smallint NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS dw.fact_paiements (     -- grain : une séquence de paiement
    order_id                 text NOT NULL,
    payment_sequential       int  NOT NULL,
    date_achat_key           int NOT NULL REFERENCES dw.dim_date (date_key),
    client_key               int NOT NULL REFERENCES dw.dim_client (client_key),
    statut_key               int NOT NULL REFERENCES dw.dim_statut_commande (statut_key),
    moyen_paiement_key       int NOT NULL REFERENCES dw.dim_moyen_paiement (moyen_paiement_key),
    payment_value            numeric(12,2) NOT NULL,
    payment_installments     smallint NOT NULL,    -- attribut, non additif
    dq_sequence_discontinue  smallint NOT NULL DEFAULT 0,
    dq_installments_corrigees smallint NOT NULL DEFAULT 0,
    PRIMARY KEY (order_id, payment_sequential)
);

CREATE TABLE IF NOT EXISTS dw.fact_evaluations (   -- grain : une évaluation
    review_id                text PRIMARY KEY,
    order_id                 text NOT NULL,
    date_creation_key        int NOT NULL REFERENCES dw.dim_date (date_key),
    date_reponse_key         int NOT NULL REFERENCES dw.dim_date (date_key),
    client_key               int NOT NULL REFERENCES dw.dim_client (client_key),
    geographie_client_key    int NOT NULL REFERENCES dw.dim_geographie (geographie_key),
    statut_key               int NOT NULL REFERENCES dw.dim_statut_commande (statut_key),
    nb_evaluations           smallint NOT NULL DEFAULT 1,
    review_score             smallint NOT NULL,    -- non additive : on moyenne
    est_negative             smallint NOT NULL,    -- 1 si note <= 2
    delai_reponse_heures     numeric(10,2),
    is_latest_review_of_order smallint NOT NULL,
    dq_avant_achat           smallint NOT NULL DEFAULT 0
);