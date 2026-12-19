-- =====================================================================
-- Olist BI - Partie 8 : Customer Intelligence et fidélisation (Q65 à Q70)
-- Requêtes SQL de référence, écrites sur le schéma clean_final (PostgreSQL 16).
-- Elles ne passent PAS par le Data Warehouse : elles servent à valider
-- les mesures DAX et les visuels Power BI de la page Customer Intelligence.
-- Ordre d'exécution : section 0 (paramètres et vues), puis une section par question.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 0. Paramètres et vues de base
-- ---------------------------------------------------------------------
CREATE SCHEMA IF NOT EXISTS p8;

-- Date de référence : lendemain du dernier mois complet (août 2018).
-- Fenêtre de rachat de la question 70 : 180 jours.
DROP TABLE IF EXISTS p8.param CASCADE;
CREATE TABLE p8.param AS
SELECT DATE '2018-09-01' AS date_ref,          -- fin d'observation (exclue)
       180               AS fenetre_j;         -- fenêtre de rachat (Q70)

-- Toutes les commandes, rattachées à la PERSONNE (customer_unique_id)
DROP VIEW IF EXISTS p8.commandes CASCADE;
CREATE VIEW p8.commandes AS
SELECT o.order_id,
       c.customer_unique_id            AS client,
       c.customer_state                AS etat,
       o.order_status,
       o.order_purchase_timestamp      AS ts_achat,
       o.order_delivered_customer_date AS ts_livraison,
       o.order_estimated_delivery_date AS ts_estimee
FROM clean_final.orders o
JOIN clean_final.customers c USING (customer_id);

-- Montants par commande (agrégés AVANT toute jointure : règle de la Partie 2)
DROP VIEW IF EXISTS p8.montants CASCADE;
CREATE VIEW p8.montants AS
SELECT order_id,
       SUM(price)         AS gmv,
       SUM(freight_value) AS transport,
       COUNT(*)           AS nb_articles
FROM clean_final.order_items
GROUP BY order_id;

-- Commande « valide » pour le RFM : ni annulée, ni indisponible, au moins un
-- article, achetée avant la date de référence.
DROP TABLE IF EXISTS p8.commandes_valides CASCADE;
CREATE TABLE p8.commandes_valides AS
SELECT c.*, m.gmv, m.transport
FROM p8.commandes c
JOIN p8.montants m USING (order_id)
CROSS JOIN p8.param p
WHERE c.order_status NOT IN ('canceled', 'unavailable')
  AND c.ts_achat < p.date_ref;
CREATE INDEX ON p8.commandes_valides (client);
CREATE INDEX ON p8.commandes_valides (order_id);
ANALYZE p8.commandes_valides;

-- Contrôle de périmètre (attendu : 98 198 commandes, 94 983 personnes,
-- GMV 13 494 255,74 ; avec les 20 commandes de sept.-oct. 2018 on retrouve
-- les 13 494 400,74 de la Partie 6)
SELECT COUNT(*) AS commandes_valides,
       COUNT(DISTINCT client) AS personnes,
       ROUND(SUM(gmv), 2) AS gmv
FROM p8.commandes_valides;

-- ---------------------------------------------------------------------
-- Q65 : variables RFM par client unique
-- R = jours entre la dernière commande valide et la date de référence
-- F = nombre de commandes valides ; M = somme des prix (hors transport)
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS p8.rfm_base CASCADE;
CREATE TABLE p8.rfm_base AS
SELECT v.client,
       (SELECT date_ref FROM p8.param) - MAX(v.ts_achat)::date AS recence_j,
       COUNT(*)                                               AS frequence,
       ROUND(SUM(v.gmv), 2)                                   AS montant,
       MIN(v.ts_achat)::date                                  AS premier_achat,
       MAX(v.ts_achat)::date                                  AS dernier_achat
FROM p8.commandes_valides v
GROUP BY v.client;

-- Statistiques descriptives (tableau du rapport)
SELECT 'Récence (j)' AS variable, COUNT(*) AS n, ROUND(AVG(recence_j),1) AS moyenne,
       MIN(recence_j) AS minimum,
       PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY recence_j) AS q1,
       PERCENTILE_CONT(0.5)  WITHIN GROUP (ORDER BY recence_j) AS mediane,
       PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY recence_j) AS q3,
       MAX(recence_j) AS maximum
FROM p8.rfm_base
UNION ALL
SELECT 'Fréquence', COUNT(*), ROUND(AVG(frequence),4), MIN(frequence),
       PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY frequence),
       PERCENTILE_CONT(0.5)  WITHIN GROUP (ORDER BY frequence),
       PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY frequence), MAX(frequence)
FROM p8.rfm_base
UNION ALL
SELECT 'Montant (BRL)', COUNT(*), ROUND(AVG(montant),2), MIN(montant),
       PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY montant),
       PERCENTILE_CONT(0.5)  WITHIN GROUP (ORDER BY montant),
       PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY montant), MAX(montant)
FROM p8.rfm_base;

-- Répartition de la fréquence (justifie le découpage manuel de F en Q66)
SELECT frequence, COUNT(*) AS personnes,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_personnes,
       ROUND(SUM(montant), 2) AS gmv
FROM p8.rfm_base GROUP BY frequence ORDER BY frequence;

-- Quintiles de chaque variable (F n'a aucune variabilité aux quintiles)
SELECT PERCENTILE_CONT(ARRAY[0.2,0.4,0.6,0.8]) WITHIN GROUP (ORDER BY recence_j) AS seuils_r,
       PERCENTILE_CONT(ARRAY[0.2,0.4,0.6,0.8]) WITHIN GROUP (ORDER BY frequence) AS seuils_f,
       PERCENTILE_CONT(ARRAY[0.2,0.4,0.6,0.8]) WITHIN GROUP (ORDER BY montant)   AS seuils_m
FROM p8.rfm_base;

-- ---------------------------------------------------------------------
-- Q66 : scores et segments RFM
-- R et M : quintiles (seuils par PERCENTILE_CONT, identiques à PERCENTILE.INC
--         en DAX ; pas de NTILE, qui départage les ex aequo au hasard).
-- F : trois classes fixes (1, 2, 3 et plus).
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS p8.rfm_seuils CASCADE;
CREATE TABLE p8.rfm_seuils AS
SELECT PERCENTILE_CONT(0.2) WITHIN GROUP (ORDER BY recence_j) AS r20,
       PERCENTILE_CONT(0.4) WITHIN GROUP (ORDER BY recence_j) AS r40,
       PERCENTILE_CONT(0.6) WITHIN GROUP (ORDER BY recence_j) AS r60,
       PERCENTILE_CONT(0.8) WITHIN GROUP (ORDER BY recence_j) AS r80,
       PERCENTILE_CONT(0.2) WITHIN GROUP (ORDER BY montant)   AS m20,
       PERCENTILE_CONT(0.4) WITHIN GROUP (ORDER BY montant)   AS m40,
       PERCENTILE_CONT(0.6) WITHIN GROUP (ORDER BY montant)   AS m60,
       PERCENTILE_CONT(0.8) WITHIN GROUP (ORDER BY montant)   AS m80
FROM p8.rfm_base;

SELECT * FROM p8.rfm_seuils;

DROP TABLE IF EXISTS p8.rfm CASCADE;
CREATE TABLE p8.rfm AS
WITH s AS (
  SELECT b.*,
         5 - ((b.recence_j > t.r20)::int + (b.recence_j > t.r40)::int
            + (b.recence_j > t.r60)::int + (b.recence_j > t.r80)::int) AS score_r,
         CASE WHEN b.frequence = 1 THEN 1 WHEN b.frequence = 2 THEN 2 ELSE 3 END AS score_f,
         1 + ((b.montant > t.m20)::int + (b.montant > t.m40)::int
            + (b.montant > t.m60)::int + (b.montant > t.m80)::int) AS score_m
  FROM p8.rfm_base b CROSS JOIN p8.rfm_seuils t
)
SELECT s.*,
       CASE
         WHEN score_f >= 2 AND score_r >= 3 THEN '1 Fidèles actifs'
         WHEN score_f >= 2                  THEN '2 Fidèles endormis'
         WHEN score_r >= 4 AND score_m >= 4 THEN '3 Nouveaux premium'
         WHEN score_r >= 4                  THEN '4 Nouveaux standard'
         WHEN score_m >= 4                  THEN '5 Gros paniers à réactiver'
         WHEN score_r >= 2                  THEN '6 Occasionnels'
         ELSE                                    '7 Perdus'
       END AS segment
FROM s;

-- Répartition des scores (contrôle : chaque quintile pèse environ 20 %,
-- sauf là où les ex aequo imposent un regroupement)
SELECT 'R' AS score, score_r AS valeur, COUNT(*) AS personnes FROM p8.rfm GROUP BY 2
UNION ALL SELECT 'F', score_f, COUNT(*) FROM p8.rfm GROUP BY 2
UNION ALL SELECT 'M', score_m, COUNT(*) FROM p8.rfm GROUP BY 2
ORDER BY 1, 2;

-- ---------------------------------------------------------------------
-- Q67 : contribution commerciale des segments
-- ---------------------------------------------------------------------
-- Note moyenne par segment : dernier avis de chaque commande valide
-- (avis créés avant l'achat exclus)
DROP VIEW IF EXISTS p8.avis_commande CASCADE;
CREATE VIEW p8.avis_commande AS
SELECT DISTINCT ON (r.order_id)
       r.order_id, r.review_score, r.review_creation_date
FROM clean_final.reviews r
JOIN clean_final.orders o USING (order_id)
WHERE r.review_creation_date >= o.order_purchase_timestamp
ORDER BY r.order_id, r.review_creation_date DESC, r.review_answer_timestamp DESC;

SELECT g.segment,
       COUNT(DISTINCT g.client)                                        AS personnes,
       ROUND(100.0 * COUNT(DISTINCT g.client) / SUM(COUNT(DISTINCT g.client)) OVER (), 2) AS pct_personnes,
       COUNT(*)                                                        AS commandes,
       ROUND(SUM(v.gmv), 2)                                            AS gmv,
       ROUND(100.0 * SUM(v.gmv) / SUM(SUM(v.gmv)) OVER (), 2)          AS pct_gmv,
       ROUND(SUM(v.gmv) / COUNT(*), 2)                                 AS panier_moyen,
       ROUND(SUM(v.gmv) / COUNT(DISTINCT g.client), 2)                 AS gmv_par_client,
       ROUND(AVG(a.review_score), 3)                                   AS score_moyen
FROM p8.rfm g
JOIN p8.commandes_valides v ON v.client = g.client
LEFT JOIN p8.avis_commande a ON a.order_id = v.order_id
GROUP BY g.segment
ORDER BY g.segment;

-- Part du GMV selon le nombre de commandes de la personne
SELECT CASE WHEN frequence = 1 THEN '1 commande' ELSE '2 commandes ou plus' END AS profil,
       COUNT(*) AS personnes,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_personnes,
       ROUND(SUM(montant), 2) AS gmv,
       ROUND(100.0 * SUM(montant) / SUM(SUM(montant)) OVER (), 2) AS pct_gmv
FROM p8.rfm GROUP BY 1 ORDER BY 1;

-- Concentration : part du GMV des 10 % et des 20 % de clients les plus dépensiers
WITH r AS (
  SELECT montant,
         PERCENT_RANK() OVER (ORDER BY montant DESC) AS pr
  FROM p8.rfm
)
SELECT ROUND(100.0 * SUM(montant) FILTER (WHERE pr < 0.10) / SUM(montant), 2) AS pct_gmv_top10,
       ROUND(100.0 * SUM(montant) FILTER (WHERE pr < 0.20) / SUM(montant), 2) AS pct_gmv_top20
FROM r;

-- ---------------------------------------------------------------------
-- Q68 : matrice de rétention par cohorte mensuelle de premier achat observé
-- Même définition que l'indicateur 49 (Partie 6) : toutes les commandes,
-- rang k = nombre de mois calendaires depuis la première commande,
-- rétention = part de la cohorte qui commande exactement au rang k.
-- Observation arrêtée à août 2018.
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS p8.cohorte_activite CASCADE;
CREATE TABLE p8.cohorte_activite AS
WITH cmd AS (
  SELECT client, DATE_TRUNC('month', ts_achat)::date AS mois
  FROM p8.commandes
  WHERE ts_achat < (SELECT date_ref FROM p8.param)
),
prem AS (SELECT client, MIN(mois) AS cohorte FROM cmd GROUP BY client)
SELECT p.cohorte,
       ((EXTRACT(YEAR FROM c.mois) - EXTRACT(YEAR FROM p.cohorte)) * 12
        + (EXTRACT(MONTH FROM c.mois) - EXTRACT(MONTH FROM p.cohorte)))::int AS rang,
       c.client
FROM cmd c JOIN prem p USING (client)
GROUP BY p.cohorte, c.mois, c.client;

DROP TABLE IF EXISTS p8.cohorte_matrice CASCADE;
CREATE TABLE p8.cohorte_matrice AS
WITH taille AS (
  SELECT cohorte, COUNT(*) AS n0 FROM p8.cohorte_activite WHERE rang = 0 GROUP BY cohorte
)
SELECT a.cohorte, t.n0 AS taille, a.rang,
       COUNT(DISTINCT a.client) AS clients,
       ROUND(100.0 * COUNT(DISTINCT a.client) / t.n0, 3) AS retention_pct
FROM p8.cohorte_activite a JOIN taille t USING (cohorte)
GROUP BY a.cohorte, t.n0, a.rang;

-- Cohorte de janvier 2018 (contrôle croisé avec la Partie 6 : 7 025 ; 24 ; 27)
SELECT rang, clients, retention_pct
FROM p8.cohorte_matrice WHERE cohorte = DATE '2018-01-01' AND rang <= 3 ORDER BY rang;

-- Matrice complète, cases observables seulement (cohorte + rang <= août 2018)
SELECT TO_CHAR(cohorte, 'YYYY-MM') AS cohorte, taille, rang, clients, retention_pct
FROM p8.cohorte_matrice
WHERE cohorte >= DATE '2017-01-01'
  AND (EXTRACT(YEAR FROM cohorte) * 12 + EXTRACT(MONTH FROM cohorte) + rang)
      <= (2018 * 12 + 8)
ORDER BY cohorte, rang;

-- ---------------------------------------------------------------------
-- Q69 : comparer les cohortes malgré les périodes d'observation incomplètes
-- (a) rétention moyenne pondérée par rang, sur les seules cohortes qui ont
--     pu être observées jusqu'à ce rang ;
-- (b) taux de rachat cumulé à horizon fixe (3 et 6 mois), cohortes éligibles.
-- ---------------------------------------------------------------------
-- (a) courbe moyenne de rétention
WITH tailles AS (
  SELECT cohorte, taille FROM p8.cohorte_matrice WHERE rang = 0 AND cohorte >= DATE '2017-01-01'
),
grille AS (
  SELECT t.cohorte, t.taille, g.rang
  FROM tailles t CROSS JOIN GENERATE_SERIES(1, 12) AS g(rang)
  WHERE (EXTRACT(YEAR FROM t.cohorte) * 12 + EXTRACT(MONTH FROM t.cohorte) + g.rang) <= (2018 * 12 + 8)
)
SELECT gr.rang,
       COUNT(*)                                   AS cohortes_observables,
       SUM(gr.taille)                             AS base_clients,
       COALESCE(SUM(m.clients), 0)                AS clients_actifs,
       ROUND(100.0 * COALESCE(SUM(m.clients), 0) / SUM(gr.taille), 3) AS retention_moy_pct
FROM grille gr
LEFT JOIN p8.cohorte_matrice m ON m.cohorte = gr.cohorte AND m.rang = gr.rang
GROUP BY gr.rang ORDER BY gr.rang;

-- (b) rachat cumulé à 3 mois (au moins une commande aux rangs 1 à 3)
WITH tailles AS (
  SELECT cohorte, taille FROM p8.cohorte_matrice WHERE rang = 0 AND cohorte >= DATE '2017-01-01'
),
cumul AS (
  SELECT cohorte, COUNT(DISTINCT client) AS racheteurs
  FROM p8.cohorte_activite WHERE rang BETWEEN 1 AND 3 GROUP BY cohorte
)
SELECT TO_CHAR(t.cohorte, 'YYYY-MM') AS cohorte, t.taille,
       COALESCE(c.racheteurs, 0) AS racheteurs_3m,
       ROUND(100.0 * COALESCE(c.racheteurs, 0) / t.taille, 3) AS rachat_cumule_3m_pct
FROM tailles t LEFT JOIN cumul c USING (cohorte)
WHERE (EXTRACT(YEAR FROM t.cohorte) * 12 + EXTRACT(MONTH FROM t.cohorte) + 3) <= (2018 * 12 + 8)
ORDER BY t.cohorte;

-- (b bis) idem à 6 mois
WITH tailles AS (
  SELECT cohorte, taille FROM p8.cohorte_matrice WHERE rang = 0 AND cohorte >= DATE '2017-01-01'
),
cumul AS (
  SELECT cohorte, COUNT(DISTINCT client) AS racheteurs
  FROM p8.cohorte_activite WHERE rang BETWEEN 1 AND 6 GROUP BY cohorte
)
SELECT TO_CHAR(t.cohorte, 'YYYY-MM') AS cohorte, t.taille,
       COALESCE(c.racheteurs, 0) AS racheteurs_6m,
       ROUND(100.0 * COALESCE(c.racheteurs, 0) / t.taille, 3) AS rachat_cumule_6m_pct
FROM tailles t LEFT JOIN cumul c USING (cohorte)
WHERE (EXTRACT(YEAR FROM t.cohorte) * 12 + EXTRACT(MONTH FROM t.cohorte) + 6) <= (2018 * 12 + 8)
ORDER BY t.cohorte;

-- ---------------------------------------------------------------------
-- Q70 : satisfaction initiale et réachat
-- Population : personnes dont la PREMIÈRE commande valide est livrée, notée
--   (avis non antérieur à l'achat) et assez ancienne pour offrir 180 jours
--   d'observation après l'envoi de l'enquête.
-- Réachat : au moins une autre commande valide passée APRÈS la création de
--   l'avis et au plus 180 jours après (une commande passée avant l'avis ne
--   peut pas avoir été influencée par la note).
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS p8.q70_base CASCADE;
CREATE TABLE p8.q70_base AS
WITH premiere AS (
  SELECT DISTINCT ON (client)
         client, order_id, ts_achat, ts_livraison, ts_estimee, order_status, gmv
  FROM p8.commandes_valides
  ORDER BY client, ts_achat, order_id
),
base AS (
  SELECT p.client, p.order_id, p.ts_achat, p.gmv AS gmv_1ere, p.ts_livraison, p.ts_estimee,
         a.review_score, a.review_creation_date
  FROM premiere p
  JOIN p8.avis_commande a USING (order_id)
  WHERE p.order_status = 'delivered'
),
rach AS (
  -- une seule jointure personne x autres commandes (2 886 personnes concernées)
  SELECT b.client,
         BOOL_OR(v.ts_achat >  b.review_creation_date
             AND v.ts_achat <= b.review_creation_date + par.fenetre_j * INTERVAL '1 day') AS r_avis,
         BOOL_OR(v.ts_achat >  b.ts_achat
             AND v.ts_achat <= b.ts_achat + par.fenetre_j * INTERVAL '1 day')             AS r_achat,
         BOOL_OR(v.ts_achat >  b.ts_achat)                                                AS r_libre
  FROM base b
  JOIN p8.commandes_valides v ON v.client = b.client AND v.order_id <> b.order_id
  CROSS JOIN p8.param par
  GROUP BY b.client
)
SELECT b.*,
       (b.ts_livraison::date > b.ts_estimee::date)  AS livree_en_retard,
       COALESCE(r.r_avis,  FALSE) AS rachat_180j_apres_avis,
       COALESCE(r.r_achat, FALSE) AS rachat_180j_apres_achat,
       COALESCE(r.r_libre, FALSE) AS rachat_sans_limite
FROM base b LEFT JOIN rach r USING (client);

-- Population éligible (observation complète de 180 jours après l'avis)
DROP VIEW IF EXISTS p8.q70_eligible CASCADE;
CREATE VIEW p8.q70_eligible AS
SELECT * FROM p8.q70_base
WHERE review_creation_date + (SELECT fenetre_j FROM p8.param) * INTERVAL '1 day'
      <= (SELECT date_ref FROM p8.param);

SELECT (SELECT COUNT(*) FROM p8.q70_base)     AS clients_avec_avis,
       (SELECT COUNT(*) FROM p8.q70_eligible) AS clients_eligibles;

-- Taux de réachat selon la note de la première commande
SELECT review_score AS note,
       COUNT(*) AS clients,
       SUM(rachat_180j_apres_avis::int) AS racheteurs,
       ROUND(100.0 * AVG(rachat_180j_apres_avis::int), 3) AS taux_rachat_pct
FROM p8.q70_eligible GROUP BY review_score ORDER BY review_score;

-- Par groupe : négatif (1-2), neutre (3), positif (4-5)
SELECT CASE WHEN review_score <= 2 THEN 'négatif (1-2)'
            WHEN review_score = 3 THEN 'neutre (3)' ELSE 'positif (4-5)' END AS groupe,
       COUNT(*) AS clients,
       SUM(rachat_180j_apres_avis::int) AS racheteurs,
       ROUND(100.0 * AVG(rachat_180j_apres_avis::int), 3) AS taux_rachat_pct
FROM p8.q70_eligible GROUP BY 1 ORDER BY 1;

-- Variantes de définition du réachat (analyse de sensibilité)
SELECT CASE WHEN review_score <= 2 THEN 'négatif (1-2)'
            WHEN review_score = 3 THEN 'neutre (3)' ELSE 'positif (4-5)' END AS groupe,
       ROUND(100.0 * AVG(rachat_180j_apres_avis::int), 3)  AS apres_avis_180j,
       ROUND(100.0 * AVG(rachat_180j_apres_achat::int), 3) AS apres_achat_180j,
       ROUND(100.0 * AVG(rachat_sans_limite::int), 3)      AS sans_limite
FROM p8.q70_eligible GROUP BY 1 ORDER BY 1;

-- Les tests statistiques (khi-deux, V de Cramér, rapport de cotes, régression
-- logistique) sont dans analyse_partie8.py, qui relit p8.q70_eligible.
