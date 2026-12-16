"""Métadonnées du dataset Olist : grains, clés, relations, dictionnaire des données.

Module partagé par audit_olist.py. Toutes les descriptions sont en français.
"""

# nom logique -> nom de fichier (sans .csv)
FILES = {
    "customers": "olist_customers_dataset",
    "geolocation": "olist_geolocation_dataset",
    "order_items": "olist_order_items_dataset",
    "payments": "olist_order_payments_dataset",
    "reviews": "olist_order_reviews_dataset",
    "orders": "olist_orders_dataset",
    "products": "olist_products_dataset",
    "sellers": "olist_sellers_dataset",
    "translation": "product_category_name_translation",
}

# Grain attendu (texte) et clé primaire retenue
GRAIN = {
    "customers": ("Une ligne par couple (commande, client) : customer_id est généré à chaque commande", ["customer_id"]),
    "geolocation": ("Un point de coordonnées GPS ; plusieurs lignes par préfixe postal (pas de clé naturelle)", None),
    "order_items": ("Un article au sein d'une commande", ["order_id", "order_item_id"]),
    "payments": ("Une séquence de paiement au sein d'une commande", ["order_id", "payment_sequential"]),
    "reviews": ("Une évaluation (review_id) liée à une commande ; review_id peut se répéter", ["review_id", "order_id"]),
    "orders": ("Une commande", ["order_id"]),
    "products": ("Un produit", ["product_id"]),
    "sellers": ("Un vendeur", ["seller_id"]),
    "translation": ("Une catégorie produit (portugais -> anglais)", ["product_category_name"]),
}

# Clés candidates testées à l'étape Q6
CANDIDATES = {
    "customers": [["customer_id"], ["customer_unique_id"]],
    "geolocation": [["geolocation_zip_code_prefix"], ["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"]],
    "order_items": [["order_id"], ["order_id", "order_item_id"]],
    "payments": [["order_id"], ["order_id", "payment_sequential"]],
    "reviews": [["review_id"], ["order_id"], ["review_id", "order_id"]],
    "orders": [["order_id"]],
    "products": [["product_id"]],
    "sellers": [["seller_id"]],
    "translation": [["product_category_name"]],
}

# Clé primaire retenue pour le modèle (après nettoyage)
PK = {
    "customers": ["customer_id"],
    "geolocation": ["geolocation_zip_code_prefix"],   # après dédoublonnage
    "order_items": ["order_id", "order_item_id"],
    "payments": ["order_id", "payment_sequential"],
    "reviews": ["review_id"],                          # après dédoublonnage
    "orders": ["order_id"],
    "products": ["product_id"],
    "sellers": ["seller_id"],
    "translation": ["product_category_name"],
}

# Clés étrangères : (enfant, colonne, parent, colonne parente, type)
FKS = [
    ("orders", "customer_id", "customers", "customer_id", "stricte"),
    ("order_items", "order_id", "orders", "order_id", "stricte"),
    ("order_items", "product_id", "products", "product_id", "stricte"),
    ("order_items", "seller_id", "sellers", "seller_id", "stricte"),
    ("payments", "order_id", "orders", "order_id", "stricte"),
    ("reviews", "order_id", "orders", "order_id", "stricte"),
    ("products", "product_category_name", "translation", "product_category_name", "stricte"),
    ("customers", "customer_zip_code_prefix", "geolocation", "geolocation_zip_code_prefix", "souple"),
    ("sellers", "seller_zip_code_prefix", "geolocation", "geolocation_zip_code_prefix", "souple"),
]

DATE_COLS = {
    "orders": ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
               "order_delivered_customer_date", "order_estimated_delivery_date"],
    "order_items": ["shipping_limit_date"],
    "reviews": ["review_creation_date", "review_answer_timestamp"],
}
NUM_COLS = {
    "geolocation": ["geolocation_lat", "geolocation_lng"],
    "order_items": ["order_item_id", "price", "freight_value"],
    "payments": ["payment_sequential", "payment_installments", "payment_value"],
    "reviews": ["review_score"],
    "products": ["product_name_lenght", "product_description_lenght", "product_photos_qty",
                 "product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm"],
}

# Colonnes obligatoires (complétude). Les champs légitimement optionnels sont exclus
# (commentaires d'avis, dates de livraison des commandes non livrées).
REQUIRED = {
    "customers": ["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city", "customer_state"],
    "geolocation": ["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng", "geolocation_city", "geolocation_state"],
    "order_items": ["order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_date", "price", "freight_value"],
    "payments": ["order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value"],
    "reviews": ["review_id", "order_id", "review_score", "review_creation_date", "review_answer_timestamp"],
    "orders": ["order_id", "customer_id", "order_status", "order_purchase_timestamp", "order_estimated_delivery_date"],
    "products": ["product_id", "product_category_name", "product_weight_g", "product_length_cm",
                 "product_height_cm", "product_width_cm"],
    "sellers": ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
    "translation": ["product_category_name", "product_category_name_english"],
}

STATES_BR = ["AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE",
             "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO"]
ORDER_STATUS = ["created", "approved", "invoiced", "processing", "shipped", "delivered", "unavailable", "canceled"]
PAYMENT_TYPES = ["credit_card", "boleto", "voucher", "debit_card"]

# Catégories absentes du fichier de traduction (à compléter manuellement)
MANUAL_TRANSLATION = {
    "pc_gamer": "pc_gamer",
    "portateis_cozinha_e_preparadores_de_alimentos": "portable_kitchen_food_preparers",
    "non_renseigne": "not_specified",
}

# Dictionnaire des données : table -> colonne -> (type logique, description)
DICT = {
    "customers": {
        "customer_id": ("Texte (hash 32)", "Identifiant du client dans la commande ; régénéré à chaque commande"),
        "customer_unique_id": ("Texte (hash 32)", "Identifiant stable de la personne ; sert de clé d'analyse client"),
        "customer_zip_code_prefix": ("Texte (5 chiffres)", "5 premiers chiffres du code postal du client"),
        "customer_city": ("Texte", "Ville du client"),
        "customer_state": ("Texte (2)", "État (UF) du client"),
    },
    "geolocation": {
        "geolocation_zip_code_prefix": ("Texte (5 chiffres)", "Préfixe de code postal (répété sur plusieurs points)"),
        "geolocation_lat": ("Décimal", "Latitude du point"),
        "geolocation_lng": ("Décimal", "Longitude du point"),
        "geolocation_city": ("Texte", "Ville associée au point"),
        "geolocation_state": ("Texte (2)", "État (UF) associé au point"),
    },
    "order_items": {
        "order_id": ("Texte (hash 32)", "Commande à laquelle appartient l'article"),
        "order_item_id": ("Entier", "Numéro séquentiel de l'article dans la commande (1, 2, 3...)"),
        "product_id": ("Texte (hash 32)", "Produit vendu"),
        "seller_id": ("Texte (hash 32)", "Vendeur de l'article"),
        "shipping_limit_date": ("Date-heure", "Date limite d'expédition par le vendeur au transporteur"),
        "price": ("Décimal (BRL)", "Prix de l'article hors transport"),
        "freight_value": ("Décimal (BRL)", "Frais de transport alloués à l'article"),
    },
    "payments": {
        "order_id": ("Texte (hash 32)", "Commande payée"),
        "payment_sequential": ("Entier", "Numéro de la séquence de paiement au sein de la commande"),
        "payment_type": ("Texte", "Moyen de paiement (credit_card, boleto, voucher, debit_card)"),
        "payment_installments": ("Entier", "Nombre de mensualités choisies"),
        "payment_value": ("Décimal (BRL)", "Montant de la séquence de paiement"),
    },
    "reviews": {
        "review_id": ("Texte (hash 32)", "Identifiant de l'évaluation (peut se répéter sur plusieurs commandes)"),
        "order_id": ("Texte (hash 32)", "Commande évaluée"),
        "review_score": ("Entier (1 à 5)", "Note de satisfaction"),
        "review_comment_title": ("Texte", "Titre du commentaire (souvent vide)"),
        "review_comment_message": ("Texte", "Corps du commentaire (souvent vide)"),
        "review_creation_date": ("Date-heure", "Date d'envoi de l'enquête de satisfaction"),
        "review_answer_timestamp": ("Date-heure", "Date de réponse du client"),
    },
    "orders": {
        "order_id": ("Texte (hash 32)", "Identifiant unique de la commande"),
        "customer_id": ("Texte (hash 32)", "Client de la commande (lien vers customers.customer_id)"),
        "order_status": ("Texte", "Statut : created, approved, invoiced, processing, shipped, delivered, unavailable, canceled"),
        "order_purchase_timestamp": ("Date-heure", "Date d'achat"),
        "order_approved_at": ("Date-heure", "Date d'approbation du paiement"),
        "order_delivered_carrier_date": ("Date-heure", "Date de remise au transporteur"),
        "order_delivered_customer_date": ("Date-heure", "Date de livraison effective au client"),
        "order_estimated_delivery_date": ("Date-heure", "Date de livraison estimée promise au client"),
    },
    "products": {
        "product_id": ("Texte (hash 32)", "Identifiant unique du produit"),
        "product_category_name": ("Texte", "Catégorie en portugais"),
        "product_name_lenght": ("Entier", "Longueur du nom du produit (orthographe d'origine « lenght »)"),
        "product_description_lenght": ("Entier", "Longueur de la description (orthographe d'origine)"),
        "product_photos_qty": ("Entier", "Nombre de photos"),
        "product_weight_g": ("Décimal (g)", "Poids en grammes"),
        "product_length_cm": ("Décimal (cm)", "Longueur"),
        "product_height_cm": ("Décimal (cm)", "Hauteur"),
        "product_width_cm": ("Décimal (cm)", "Largeur"),
    },
    "sellers": {
        "seller_id": ("Texte (hash 32)", "Identifiant unique du vendeur"),
        "seller_zip_code_prefix": ("Texte (5 chiffres)", "Préfixe de code postal du vendeur"),
        "seller_city": ("Texte", "Ville du vendeur"),
        "seller_state": ("Texte (2)", "État (UF) du vendeur"),
    },
    "translation": {
        "product_category_name": ("Texte", "Catégorie en portugais"),
        "product_category_name_english": ("Texte", "Catégorie en anglais"),
    },
}
