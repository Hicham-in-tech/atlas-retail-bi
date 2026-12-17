# Dictionnaire de données

Généré par `scripts/make_data_dictionary.py` à partir de `retail_bi/contracts.py`.

## Source `sales` (`sales.csv`)

| Colonne | Type | Contrainte | Clé |
|---|---|---|---|
| `line_id` | texte | `L` + 8 chiffres, unique | primaire |
| `order_id` | texte | `O` + 7 chiffres |  |
| `order_date` | date ISO | dans la période couverte |  |
| `product_id` | texte | `P` + 3 chiffres |  |
| `customer_id` | texte | `C` + 4 chiffres |  |
| `store_id` | texte | `S` + 2 chiffres |  |
| `quantity` | entier | de 1 à 1 000 |  |
| `unit_price_mad` | décimal (2) | > 0 et ≤ 100 000 MAD |  |
| `discount_rate` | décimal (2) | de 0 à 1 |  |
| `status` | texte | `completed` ou `cancelled` |  |

## Source `products` (`products.xlsx`)

| Colonne | Type | Contrainte | Clé |
|---|---|---|---|
| `product_id` | texte | `P` + 3 chiffres | primaire |
| `product_name` | texte | obligatoire |  |
| `category` | texte | Electronics, Furniture, Clothing ou Accessories |  |
| `unit_cost_mad` | décimal (2) | ≥ 0 |  |

## Source `customers` (`customers.sqlite`)

| Colonne | Type | Contrainte | Clé |
|---|---|---|---|
| `customer_id` | texte | `C` + 4 chiffres | primaire |
| `customer_name` | texte | obligatoire |  |
| `segment` | texte | Consumer, Small Business ou Corporate |  |
| `city` | texte | obligatoire |  |

## Source `stores` (`stores.json`)

| Colonne | Type | Contrainte | Clé |
|---|---|---|---|
| `store_id` | texte | `S` + 2 chiffres | primaire |
| `store_name` | texte | obligatoire |  |
| `city` | texte | obligatoire |  |
| `region` | texte | obligatoire |  |

## Motifs de rejet (par ordre de priorité)

| # | Code | Signification |
|---|---|---|
| 1 | `EXACT_DUPLICATE` | ligne identique déjà vue (retirée, non rejetée) |
| 2 | `KEY_CONFLICT` | même identifiant, contenu différent |
| 3 | `MISSING_REQUIRED` | identifiant vide |
| 4 | `INVALID_ID_FORMAT` | identifiant mal formé |
| 5 | `MISSING_DATE` | date vide |
| 6 | `INVALID_DATE` | date impossible |
| 7 | `DATE_OUT_OF_RANGE` | date hors période |
| 8 | `INVALID_QUANTITY` | quantité invalide |
| 9 | `INVALID_PRICE` | prix invalide |
| 10 | `INVALID_DISCOUNT` | remise invalide |
| 11 | `INVALID_STATUS` | statut inconnu |
| 12 | `UNKNOWN_PRODUCT` | produit absent du référentiel |
| 13 | `UNKNOWN_CUSTOMER` | client absent du référentiel |
| 14 | `UNKNOWN_STORE` | magasin absent du référentiel |
| 15 | `ORDER_INCOHERENT` | lignes d'une commande en désaccord (date, client, magasin ou statut) |

## Tables de l'entrepôt

| Table | Contenu |
|---|---|
| `dim_date` | une ligne par jour (date_id, date, mois, trimestre, année) |
| `dim_product` | product_id, nom, catégorie, coût unitaire |
| `dim_customer` | customer_id, nom, segment, ville |
| `dim_store` | store_id, nom, ville, région |
| `fact_sales` | grain : une ligne de vente acceptée ; quantité, prix, remise, revenu net, coût, marge |
