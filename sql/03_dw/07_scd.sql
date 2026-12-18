-- Q25 - SCD de type 2 : historique des adresses des clients, reconstruit depuis les vraies commandes. Rejouable.
-- dim_client reste en type 1 et n'est pas modifiée : les faits déjà chargés ne bougent pas.
-- Une version = une suite de commandes consécutives d'une même personne avec la même adresse (code postal, ville, État).
-- Intervalle demi-ouvert : date_debut <= achat < date_fin.

CREATE TABLE IF NOT EXISTS dw.dim_client_scd2 (
    client_scd2_key int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    client_key         int NOT NULL REFERENCES dw.dim_client (client_key),
    customer_unique_id text NOT NULL,
    code_postal        text,
    ville              text,
    etat               text,
    date_debut         timestamp NOT NULL,
    date_fin           timestamp NOT NULL,      -- 9999-12-31 pour la version courante
    est_courant        boolean NOT NULL
);

TRUNCATE dw.dim_client_scd2 RESTART IDENTITY;

INSERT INTO dw.dim_client_scd2 (client_key, customer_unique_id, code_postal, ville, etat,
                                date_debut, date_fin, est_courant)
WITH cmd AS (
    SELECT c.customer_unique_id AS uid, o.order_id, o.order_purchase_timestamp AS ts,
           c.customer_zip_code_prefix AS zip, c.customer_city AS city, c.customer_state AS st,
           concat_ws('|', c.customer_zip_code_prefix, c.customer_city, c.customer_state) AS adresse
    FROM clean_final.orders o
    JOIN clean_final.customers c ON c.customer_id = o.customer_id
), chg AS (                                      -- 1 si l'adresse change par rapport à la commande précédente
    SELECT *, (adresse IS DISTINCT FROM lag(adresse) OVER w)::int AS nouvelle
    FROM cmd
    WINDOW w AS (PARTITION BY uid ORDER BY ts, order_id)
), grp AS (                                      -- numéro de version au sein de la personne
    SELECT *, sum(nouvelle) OVER (PARTITION BY uid ORDER BY ts, order_id) AS g FROM chg
), ver AS (
    SELECT uid, g, min(zip) AS zip, min(city) AS city, min(st) AS st, min(ts) AS debut
    FROM grp GROUP BY uid, g
)
SELECT dc.client_key, v.uid, v.zip, v.city, v.st, v.debut,
       coalesce(lead(v.debut) OVER (PARTITION BY v.uid ORDER BY v.g), timestamp '9999-12-31'),
       lead(v.debut) OVER (PARTITION BY v.uid ORDER BY v.g) IS NULL
FROM ver v
JOIN dw.dim_client dc ON dc.customer_unique_id = v.uid;

CREATE INDEX IF NOT EXISTS idx_scd2_client ON dw.dim_client_scd2 (client_key, date_debut);
ANALYZE dw.dim_client_scd2;
