-- Q26 - Index sur les clés étrangères des faits, puis statistiques. Rejouable (IF NOT EXISTS).
-- Les clés primaires (order_id, ...) sont déjà indexées par PostgreSQL.

-- fact_ventes
CREATE INDEX IF NOT EXISTS ix_fventes_date_achat   ON dw.fact_ventes (date_achat_key);
CREATE INDEX IF NOT EXISTS ix_fventes_date_limite  ON dw.fact_ventes (date_limite_exped_key);
CREATE INDEX IF NOT EXISTS ix_fventes_client       ON dw.fact_ventes (client_key);
CREATE INDEX IF NOT EXISTS ix_fventes_vendeur      ON dw.fact_ventes (vendeur_key);
CREATE INDEX IF NOT EXISTS ix_fventes_produit      ON dw.fact_ventes (produit_key);
CREATE INDEX IF NOT EXISTS ix_fventes_geo_client   ON dw.fact_ventes (geographie_client_key);
CREATE INDEX IF NOT EXISTS ix_fventes_geo_vendeur  ON dw.fact_ventes (geographie_vendeur_key);
CREATE INDEX IF NOT EXISTS ix_fventes_statut       ON dw.fact_ventes (statut_key);

-- fact_commandes
CREATE INDEX IF NOT EXISTS ix_fcmd_date_achat      ON dw.fact_commandes (date_achat_key);
CREATE INDEX IF NOT EXISTS ix_fcmd_date_approb     ON dw.fact_commandes (date_approbation_key);
CREATE INDEX IF NOT EXISTS ix_fcmd_date_transp     ON dw.fact_commandes (date_transporteur_key);
CREATE INDEX IF NOT EXISTS ix_fcmd_date_livraison  ON dw.fact_commandes (date_livraison_key);
CREATE INDEX IF NOT EXISTS ix_fcmd_date_estimee    ON dw.fact_commandes (date_estimee_key);
CREATE INDEX IF NOT EXISTS ix_fcmd_client          ON dw.fact_commandes (client_key);
CREATE INDEX IF NOT EXISTS ix_fcmd_geo_client      ON dw.fact_commandes (geographie_client_key);
CREATE INDEX IF NOT EXISTS ix_fcmd_statut          ON dw.fact_commandes (statut_key);

-- fact_paiements
CREATE INDEX IF NOT EXISTS ix_fpay_date_achat      ON dw.fact_paiements (date_achat_key);
CREATE INDEX IF NOT EXISTS ix_fpay_client          ON dw.fact_paiements (client_key);
CREATE INDEX IF NOT EXISTS ix_fpay_statut          ON dw.fact_paiements (statut_key);
CREATE INDEX IF NOT EXISTS ix_fpay_moyen           ON dw.fact_paiements (moyen_paiement_key);

-- fact_evaluations (order_id : clé de rapprochement avec les autres faits)
CREATE INDEX IF NOT EXISTS ix_feval_order          ON dw.fact_evaluations (order_id);
CREATE INDEX IF NOT EXISTS ix_feval_date_creation  ON dw.fact_evaluations (date_creation_key);
CREATE INDEX IF NOT EXISTS ix_feval_date_reponse   ON dw.fact_evaluations (date_reponse_key);
CREATE INDEX IF NOT EXISTS ix_feval_client         ON dw.fact_evaluations (client_key);
CREATE INDEX IF NOT EXISTS ix_feval_geo_client     ON dw.fact_evaluations (geographie_client_key);
CREATE INDEX IF NOT EXISTS ix_feval_statut         ON dw.fact_evaluations (statut_key);

-- Statistiques pour le planificateur, après chargement
ANALYZE dw.fact_ventes;
ANALYZE dw.fact_commandes;
ANALYZE dw.fact_paiements;
ANALYZE dw.fact_evaluations;
ANALYZE dw.dim_client;
ANALYZE dw.dim_vendeur;
ANALYZE dw.dim_produit;
ANALYZE dw.dim_geographie;
ANALYZE dw.dim_date;
