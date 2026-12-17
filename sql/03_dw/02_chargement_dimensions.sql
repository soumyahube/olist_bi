-- Q23 - Chargement des dimensions depuis clean_final (rejouable)

INSERT INTO dw.dim_client (customer_unique_id, code_postal, ville, etat)
SELECT DISTINCT ON (c.customer_unique_id)
       c.customer_unique_id, c.customer_zip_code_prefix, c.customer_city, c.customer_state
FROM clean_final.customers c
JOIN clean_final.orders o USING (customer_id)
ORDER BY c.customer_unique_id, o.order_purchase_timestamp DESC, o.order_id DESC   -- dernière commande
ON CONFLICT (customer_unique_id) DO UPDATE
   SET code_postal = excluded.code_postal, ville = excluded.ville, etat = excluded.etat;

INSERT INTO dw.dim_vendeur (seller_id, code_postal, ville, etat)
SELECT seller_id, seller_zip_code_prefix, seller_city, seller_state FROM clean_final.sellers
ON CONFLICT (seller_id) DO UPDATE
   SET code_postal = excluded.code_postal, ville = excluded.ville, etat = excluded.etat;

INSERT INTO dw.dim_produit (product_id, categorie_pt, categorie_en, poids_g, longueur_cm, hauteur_cm, largeur_cm, nb_photos)
SELECT p.product_id, p.product_category_name, coalesce(t.product_category_name_english, 'not_specified'),
       p.product_weight_g, p.product_length_cm, p.product_height_cm, p.product_width_cm, p.product_photos_qty
FROM clean_final.products p
LEFT JOIN clean_final.translation t USING (product_category_name)
ON CONFLICT (product_id) DO UPDATE
   SET categorie_pt = excluded.categorie_pt, categorie_en = excluded.categorie_en, poids_g = excluded.poids_g,
       longueur_cm = excluded.longueur_cm, hauteur_cm = excluded.hauteur_cm,
       largeur_cm = excluded.largeur_cm, nb_photos = excluded.nb_photos;

INSERT INTO dw.dim_geographie (code_postal, latitude, longitude, ville, etat, nb_points)
SELECT geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state, nb_points
FROM clean_final.geolocation
ON CONFLICT (code_postal) DO UPDATE
   SET latitude = excluded.latitude, longitude = excluded.longitude, ville = excluded.ville,
       etat = excluded.etat, nb_points = excluded.nb_points;

INSERT INTO dw.dim_statut_commande (order_status, libelle, est_exclu_gmv) VALUES
    ('created', 'Créée', false), ('approved', 'Approuvée', false), ('invoiced', 'Facturée', false),
    ('processing', 'En préparation', false), ('shipped', 'Expédiée', false), ('delivered', 'Livrée', false),
    ('unavailable', 'Indisponible', true), ('canceled', 'Annulée', true)
ON CONFLICT (order_status) DO NOTHING;

INSERT INTO dw.dim_moyen_paiement (payment_type, libelle) VALUES
    ('credit_card', 'Carte de crédit'), ('boleto', 'Boleto'), ('voucher', 'Bon d''achat'), ('debit_card', 'Carte de débit')
ON CONFLICT (payment_type) DO NOTHING;