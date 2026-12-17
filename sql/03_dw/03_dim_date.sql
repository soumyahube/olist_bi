-- Q24 - Remplissage de dw.dim_date (2016-01-01 -> 2020-12-31) et rôles temporels. Rejouable.

WITH bornes AS (
    SELECT min(order_purchase_timestamp)::date AS dmin,
           max(order_purchase_timestamp)::date AS dmax
    FROM clean_final.orders
),
paques(annee, dimanche) AS (
    VALUES (2016, DATE '2016-03-27'), (2017, DATE '2017-04-16'), (2018, DATE '2018-04-01'),
           (2019, DATE '2019-04-21'), (2020, DATE '2020-04-12')
),
feries AS (
    SELECT make_date(a, m, j) AS d
    FROM generate_series(2016, 2020) AS a,
         (VALUES (1,1), (4,21), (5,1), (9,7), (10,12), (11,2), (11,15), (12,25)) AS f(m, j)
    UNION SELECT dimanche - 47 FROM paques        -- Carnaval (mardi)
    UNION SELECT dimanche - 2  FROM paques        -- Vendredi saint
    UNION SELECT dimanche + 60 FROM paques       -- Corpus Christi
),
jours AS (
    SELECT d::date AS d FROM generate_series(DATE '2016-01-01', DATE '2020-12-31', INTERVAL '1 day') AS g(d)
)
INSERT INTO dw.dim_date (date_key, date_complete, annee, trimestre, mois, libelle_mois, annee_mois,
                         semaine_iso, jour_semaine, libelle_jour, est_weekend, est_ferie, est_periode_complete)
SELECT to_char(j.d, 'YYYYMMDD')::int,
       j.d,
       extract(year FROM j.d)::smallint,
       extract(quarter FROM j.d)::smallint,
       extract(month FROM j.d)::smallint,
       (ARRAY['janvier','février','mars','avril','mai','juin','juillet','août','septembre','octobre','novembre','décembre'])[extract(month FROM j.d)::int],
       to_char(j.d, 'YYYY-MM'),
       extract(week FROM j.d)::smallint,
       extract(isodow FROM j.d)::smallint,
       (ARRAY['lundi','mardi','mercredi','jeudi','vendredi','samedi','dimanche'])[extract(isodow FROM j.d)::int],
       extract(isodow FROM j.d) IN (6, 7),
       j.d IN (SELECT d FROM feries),
       (date_trunc('month', j.d)::date >= b.dmin
        AND (date_trunc('month', j.d) + INTERVAL '1 month - 1 day')::date <= b.dmax)
FROM jours j CROSS JOIN bornes b
ON CONFLICT (date_key) DO UPDATE
   SET date_complete = excluded.date_complete, annee = excluded.annee, trimestre = excluded.trimestre,
       mois = excluded.mois, libelle_mois = excluded.libelle_mois, annee_mois = excluded.annee_mois,
       semaine_iso = excluded.semaine_iso, jour_semaine = excluded.jour_semaine,
       libelle_jour = excluded.libelle_jour, est_weekend = excluded.est_weekend,
       est_ferie = excluded.est_ferie, est_periode_complete = excluded.est_periode_complete;

-- Rôles temporels : une vue par rôle, sur la même table physique
CREATE OR REPLACE VIEW dw.dim_date_achat            AS SELECT * FROM dw.dim_date;
CREATE OR REPLACE VIEW dw.dim_date_approbation      AS SELECT * FROM dw.dim_date;
CREATE OR REPLACE VIEW dw.dim_date_transporteur     AS SELECT * FROM dw.dim_date;
CREATE OR REPLACE VIEW dw.dim_date_livraison        AS SELECT * FROM dw.dim_date;
CREATE OR REPLACE VIEW dw.dim_date_estimee          AS SELECT * FROM dw.dim_date;
CREATE OR REPLACE VIEW dw.dim_date_limite_expedition AS SELECT * FROM dw.dim_date;
CREATE OR REPLACE VIEW dw.dim_date_creation_eval    AS SELECT * FROM dw.dim_date;
CREATE OR REPLACE VIEW dw.dim_date_reponse_eval     AS SELECT * FROM dw.dim_date;