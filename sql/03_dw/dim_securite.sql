-- =====================================================
-- 07_dim_securite.sql : table de sécurité RLS (Q87)
-- Rôle : associer un utilisateur Power BI aux États autorisés
-- Idempotent : peut être relancé sans dupliquer les lignes
-- =====================================================

CREATE SCHEMA IF NOT EXISTS dw;

CREATE TABLE IF NOT EXISTS dw.dim_securite (
    user_email  TEXT    NOT NULL,
    state_code  CHAR(2) NOT NULL,
    PRIMARY KEY (user_email, state_code)
);

-- Rechargement complet : la table est une configuration, pas un historique
TRUNCATE TABLE dw.dim_securite;

INSERT INTO dw.dim_securite (user_email, state_code) VALUES
('direction.generale@olist.test', 'SP'),
('direction.generale@olist.test', 'RJ'),
('direction.generale@olist.test', 'MG'),
('resp.sp@olist.test',            'SP'),
('resp.nord@olist.test',          'PA'),
('resp.nord@olist.test',          'AM');

-- Contrôle : chaque État de la table de sécurité doit exister dans la dimension client
SELECT s.user_email, s.state_code
FROM   dw.dim_securite s
LEFT JOIN (SELECT DISTINCT etat FROM dw.dim_client) c
       ON c.etat = s.state_code
WHERE  c.etat IS NULL;   -- doit renvoyer 0 ligne