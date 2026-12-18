-- ============================================================
-- Q50 : ajout au DW des 3 délais manquants dans dw.fact_commandes
-- Le modèle Power BI n'a que delai_livraison_jours, retard_jours et livree_a_temps ;
-- les délais d'approbation, de préparation et de transport n'existent pas.
--
-- Règles (identiques à validation_partie6.sql, Q50) :
--   * commandes au statut delivered seulement
--   * chaque délai est NULL si la chronologie de SON étape est incohérente
--   * jours décimaux (secondes / 86400)
--
-- À faire aussi : ajouter ces 3 colonnes au script de chargement de dw.fact_commandes (Partie 4),
-- sinon un rechargement complet les supprimerait. Puis, dans Power BI : Accueil > Actualiser.
-- ============================================================
ALTER TABLE dw.fact_commandes
    ADD COLUMN IF NOT EXISTS delai_approbation_j numeric(10,3),
    ADD COLUMN IF NOT EXISTS delai_preparation_j numeric(10,3),
    ADD COLUMN IF NOT EXISTS delai_transport_j   numeric(10,3);

UPDATE dw.fact_commandes f
SET delai_approbation_j = CASE WHEN o.order_approved_at >= o.order_purchase_timestamp
        THEN EXTRACT(epoch FROM o.order_approved_at - o.order_purchase_timestamp) / 86400 END,
    delai_preparation_j = CASE WHEN o.order_delivered_carrier_date >= o.order_approved_at
        THEN EXTRACT(epoch FROM o.order_delivered_carrier_date - o.order_approved_at) / 86400 END,
    delai_transport_j   = CASE WHEN o.order_delivered_customer_date >= o.order_delivered_carrier_date
        THEN EXTRACT(epoch FROM o.order_delivered_customer_date - o.order_delivered_carrier_date) / 86400 END
FROM clean_final.orders o
WHERE o.order_id = f.order_id
  AND o.order_status = 'delivered';

-- Contrôle : doit redonner les valeurs de validation_partie6.sql, Q50
SELECT ROUND(AVG(delai_approbation_j), 3) AS approbation_j,
       ROUND(AVG(delai_preparation_j), 3) AS preparation_j,
       ROUND(AVG(delai_transport_j),   3) AS transport_j
FROM dw.fact_commandes;
