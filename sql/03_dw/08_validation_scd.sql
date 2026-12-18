-- Q25 - Simulation du SCD de type 1 (modification puis restauration) et contrôles du SCD de type 2.
-- La simulation modifie dim_client le temps du script, puis la restaure : le DW n'est pas altéré (tout est annulé en cas d'erreur).

-- Personne choisie : la plus petite clé parmi celles qui ont plusieurs adresses dans l'historique
CREATE TEMP TABLE scd1 ON COMMIT DROP AS
SELECT d.client_key, d.ville AS ville_avant, d.etat AS etat_avant, NULL::text AS ville_apres, NULL::text AS etat_apres
FROM dw.dim_client d
WHERE d.client_key = (SELECT client_key FROM dw.dim_client_scd2 GROUP BY client_key
                      HAVING count(*) > 1 ORDER BY client_key LIMIT 1);

-- Type 1 : l'adresse est écrasée, l'ancienne valeur disparaît
UPDATE dw.dim_client SET ville = 'ville modifiee (simulation)', etat = 'ZZ'
WHERE client_key = (SELECT client_key FROM scd1);

UPDATE scd1 s SET ville_apres = d.ville, etat_apres = d.etat
FROM dw.dim_client d WHERE d.client_key = s.client_key;

-- Conséquence : toutes les commandes du client, même anciennes, voient la nouvelle adresse
CREATE TEMP TABLE scd1_impact ON COMMIT DROP AS
SELECT count(*) AS n_cmd, count(*) FILTER (WHERE d.ville = 'ville modifiee (simulation)') AS n_nouvelle
FROM dw.fact_commandes f
JOIN dw.dim_client d ON d.client_key = f.client_key
WHERE f.client_key = (SELECT client_key FROM scd1);

-- Restauration
UPDATE dw.dim_client d SET ville = s.ville_avant, etat = s.etat_avant
FROM scd1 s WHERE d.client_key = s.client_key;

WITH
jr AS (   -- chaque commande rejoint la version d'adresse en vigueur à sa date d'achat
    SELECT count(*) AS n, count(DISTINCT f.order_id) AS d, sum(f.gmv) AS s
    FROM dw.fact_commandes f
    JOIN dw.dim_client_scd2 s ON s.client_key = f.client_key AND f.achat_ts >= s.date_debut AND f.achat_ts < s.date_fin
),
res (ord, test, verification, observe, ok) AS (

-- ============================ Dimensions dégénérées ============================
SELECT 1, 'Q25', 'dimensions dégénérées présentes dans les faits (order_id, order_item_id, payment_sequential, review_id)',
       (SELECT count(*) FROM information_schema.columns WHERE table_schema = 'dw' AND (
            (table_name = 'fact_ventes' AND column_name IN ('order_id', 'order_item_id'))
         OR (table_name = 'fact_commandes' AND column_name = 'order_id')
         OR (table_name = 'fact_paiements' AND column_name IN ('order_id', 'payment_sequential'))
         OR (table_name = 'fact_evaluations' AND column_name IN ('review_id', 'order_id'))))::text,
       (SELECT count(*) FROM information_schema.columns WHERE table_schema = 'dw' AND (
            (table_name = 'fact_ventes' AND column_name IN ('order_id', 'order_item_id'))
         OR (table_name = 'fact_commandes' AND column_name = 'order_id')
         OR (table_name = 'fact_paiements' AND column_name IN ('order_id', 'payment_sequential'))
         OR (table_name = 'fact_evaluations' AND column_name IN ('review_id', 'order_id')))) = 7
UNION ALL
SELECT 2, 'Q25', 'drill-across par order_id : commandes de fact_ventes retrouvées dans fact_commandes',
       (SELECT count(DISTINCT v.order_id) FROM dw.fact_ventes v JOIN dw.fact_commandes c USING (order_id))
    || ' = ' || (SELECT count(DISTINCT order_id) FROM dw.fact_ventes),
       (SELECT count(DISTINCT v.order_id) FROM dw.fact_ventes v JOIN dw.fact_commandes c USING (order_id))
     = (SELECT count(DISTINCT order_id) FROM dw.fact_ventes)

-- ============================ SCD de type 1 ============================
UNION ALL
SELECT 3, 'Q25', 'SCD1 : un UPDATE écrase l''adresse, sans historique (avant -> après)',
       coalesce(ville_avant, '-') || ' / ' || coalesce(etat_avant, '-') || ' -> ' || ville_apres || ' / ' || etat_apres,
       ville_apres IS DISTINCT FROM ville_avant FROM scd1
UNION ALL
SELECT 4, 'Q25', 'SCD1 : toutes les commandes du client voient la nouvelle adresse (vues avec la nouvelle sur total)',
       n_nouvelle || ' sur ' || n_cmd, n_cmd > 0 AND n_nouvelle = n_cmd FROM scd1_impact
UNION ALL
SELECT 5, 'Q25', 'SCD1 : dim_client restaurée après la simulation',
       (SELECT d.ville FROM dw.dim_client d WHERE d.client_key = s.client_key),
       (SELECT d.ville FROM dw.dim_client d WHERE d.client_key = s.client_key) IS NOT DISTINCT FROM s.ville_avant FROM scd1 s

-- ============================ SCD de type 2 ============================
UNION ALL
SELECT 6, 'Q25', 'SCD2 : personnes dans dim_client_scd2 = personnes de dim_client',
       (SELECT count(DISTINCT client_key) FROM dw.dim_client_scd2) || ' = ' || (SELECT count(*) FROM dw.dim_client WHERE client_key <> -1),
       (SELECT count(DISTINCT client_key) FROM dw.dim_client_scd2) = (SELECT count(*) FROM dw.dim_client WHERE client_key <> -1)
UNION ALL
SELECT 7, 'Q25', 'SCD2 : personnes ayant plusieurs versions (adresse modifiée) ; versions au total',
       (SELECT count(*) FROM (SELECT 1 FROM dw.dim_client_scd2 GROUP BY client_key HAVING count(*) > 1) t) || ' ; '
    || (SELECT count(*) FROM dw.dim_client_scd2),
       (SELECT count(*) FROM (SELECT 1 FROM dw.dim_client_scd2 GROUP BY client_key HAVING count(*) > 1) t) > 0
UNION ALL
SELECT 8, 'Q25', 'SCD2 : une seule version courante par personne',
       (SELECT count(*) FILTER (WHERE est_courant) FROM dw.dim_client_scd2) || ' = ' || (SELECT count(DISTINCT client_key) FROM dw.dim_client_scd2),
       (SELECT count(*) FILTER (WHERE est_courant) FROM dw.dim_client_scd2) = (SELECT count(DISTINCT client_key) FROM dw.dim_client_scd2)
UNION ALL
SELECT 9, 'Q25', 'SCD2 : versions qui se chevauchent pour une même personne',
       (SELECT count(*) FROM dw.dim_client_scd2 a JOIN dw.dim_client_scd2 b
            ON a.client_key = b.client_key AND a.client_scd2_key < b.client_scd2_key
           AND a.date_debut < b.date_fin AND b.date_debut < a.date_fin)::text,
       (SELECT count(*) FROM dw.dim_client_scd2 a JOIN dw.dim_client_scd2 b
            ON a.client_key = b.client_key AND a.client_scd2_key < b.client_scd2_key
           AND a.date_debut < b.date_fin AND b.date_debut < a.date_fin) = 0
UNION ALL
SELECT 10, 'Q25', 'SCD2 : chaque commande retrouve exactement une version (lignes ; commandes distinctes ; GMV)',
       jr.n || ' ; ' || jr.d || ' ; ' || jr.s, jr.n = 99441 AND jr.d = 99441 AND jr.s = 13591643.70 FROM jr
UNION ALL
SELECT 11, 'Q25', 'SCD2 : adresse de la version retrouvée différente de celle de la commande',
       (SELECT count(*) FROM dw.fact_commandes f
          JOIN dw.dim_client_scd2 s ON s.client_key = f.client_key AND f.achat_ts >= s.date_debut AND f.achat_ts < s.date_fin
          JOIN clean_final.orders o ON o.order_id = f.order_id
          JOIN clean_final.customers c ON c.customer_id = o.customer_id
         WHERE (s.code_postal, s.ville, s.etat) IS DISTINCT FROM (c.customer_zip_code_prefix, c.customer_city, c.customer_state))::text,
       (SELECT count(*) FROM dw.fact_commandes f
          JOIN dw.dim_client_scd2 s ON s.client_key = f.client_key AND f.achat_ts >= s.date_debut AND f.achat_ts < s.date_fin
          JOIN clean_final.orders o ON o.order_id = f.order_id
          JOIN clean_final.customers c ON c.customer_id = o.customer_id
         WHERE (s.code_postal, s.ville, s.etat) IS DISTINCT FROM (c.customer_zip_code_prefix, c.customer_city, c.customer_state)) = 0
UNION ALL
SELECT 12, 'Q25', 'type 1 seul : commandes dont l''adresse de dim_client diffère de celle de l''achat (ce que le type 2 corrige)',
       (SELECT count(*) FROM dw.fact_commandes f
          JOIN dw.dim_client d ON d.client_key = f.client_key
          JOIN clean_final.orders o ON o.order_id = f.order_id
          JOIN clean_final.customers c ON c.customer_id = o.customer_id
         WHERE (d.code_postal, d.ville, d.etat) IS DISTINCT FROM (c.customer_zip_code_prefix, c.customer_city, c.customer_state))::text,
       (SELECT count(*) FROM dw.fact_commandes f
          JOIN dw.dim_client d ON d.client_key = f.client_key
          JOIN clean_final.orders o ON o.order_id = f.order_id
          JOIN clean_final.customers c ON c.customer_id = o.customer_id
         WHERE (d.code_postal, d.ville, d.etat) IS DISTINCT FROM (c.customer_zip_code_prefix, c.customer_city, c.customer_state)) > 0
)
SELECT test, verification, observe, CASE WHEN ok THEN 'OK' ELSE 'ECHEC' END AS resultat
FROM res
ORDER BY ord;
