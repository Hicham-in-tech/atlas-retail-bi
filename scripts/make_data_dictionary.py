"""Generate ``reports/data_dictionary.md`` from ``retail_bi.contracts``. Task owner: Aicha.

Usage: ``python scripts/make_data_dictionary.py [--out reports/data_dictionary.md]``
"""

from __future__ import annotations

import argparse
from pathlib import Path

from retail_bi.contracts import REASON_PRECEDENCE, SOURCE_FILES, SOURCES, ReasonCode

ROOT = Path(__file__).resolve().parents[1]

#: column -> (type, constraint), following docs/06 section 3.
DESCRIPTIONS: dict[str, tuple[str, str]] = {
    "line_id": ("texte", "`L` + 8 chiffres, unique"), "order_id": ("texte", "`O` + 7 chiffres"),
    "order_date": ("date ISO", "dans la période couverte"), "product_id": ("texte", "`P` + 3 chiffres"),
    "customer_id": ("texte", "`C` + 4 chiffres"), "store_id": ("texte", "`S` + 2 chiffres"),
    "quantity": ("entier", "de 1 à 1 000"), "unit_price_mad": ("décimal (2)", "> 0 et ≤ 100 000 MAD"),
    "discount_rate": ("décimal (2)", "de 0 à 1"), "status": ("texte", "`completed` ou `cancelled`"),
    "product_name": ("texte", "obligatoire"),
    "category": ("texte", "Electronics, Furniture, Clothing ou Accessories"),
    "unit_cost_mad": ("décimal (2)", "≥ 0"), "customer_name": ("texte", "obligatoire"),
    "segment": ("texte", "Consumer, Small Business ou Corporate"), "city": ("texte", "obligatoire"),
    "store_name": ("texte", "obligatoire"), "region": ("texte", "obligatoire"),
}

REASONS_FR: dict[ReasonCode, str] = {
    ReasonCode.EXACT_DUPLICATE: "ligne identique déjà vue (retirée, non rejetée)",
    ReasonCode.KEY_CONFLICT: "même identifiant, contenu différent",
    ReasonCode.MISSING_REQUIRED: "identifiant vide", ReasonCode.INVALID_ID_FORMAT: "identifiant mal formé",
    ReasonCode.MISSING_DATE: "date vide", ReasonCode.INVALID_DATE: "date impossible",
    ReasonCode.DATE_OUT_OF_RANGE: "date hors période", ReasonCode.INVALID_QUANTITY: "quantité invalide",
    ReasonCode.INVALID_PRICE: "prix invalide", ReasonCode.INVALID_DISCOUNT: "remise invalide",
    ReasonCode.INVALID_STATUS: "statut inconnu", ReasonCode.UNKNOWN_PRODUCT: "produit absent du référentiel",
    ReasonCode.UNKNOWN_CUSTOMER: "client absent du référentiel",
    ReasonCode.UNKNOWN_STORE: "magasin absent du référentiel",
    ReasonCode.ORDER_INCOHERENT: "lignes d'une commande en désaccord (date, client, magasin ou statut)",
}

WAREHOUSE: dict[str, str] = {
    "dim_date": "une ligne par jour (date_id, date, mois, trimestre, année)",
    "dim_product": "product_id, nom, catégorie, coût unitaire",
    "dim_customer": "customer_id, nom, segment, ville",
    "dim_store": "store_id, nom, ville, région",
    "fact_sales": "grain : une ligne de vente acceptée ; quantité, prix, remise, revenu net, coût, marge",
}


def build() -> str:
    lines = ["# Dictionnaire de données", "", "Généré par `scripts/make_data_dictionary.py` à partir de "
             "`retail_bi/contracts.py`.", ""]
    for schema in SOURCES.values():
        lines += [f"## Source `{schema.name}` (`{SOURCE_FILES[schema.name]}`)", "",
                  "| Colonne | Type | Contrainte | Clé |", "|---|---|---|---|"]
        for column in schema.columns:
            kind, rule = DESCRIPTIONS[column]
            lines.append(f"| `{column}` | {kind} | {rule} | {'primaire' if column == schema.primary_key else ''} |")
        lines.append("")
    lines += ["## Motifs de rejet (par ordre de priorité)", "", "| # | Code | Signification |", "|---|---|---|"]
    lines += [f"| {i} | `{code}` | {REASONS_FR[code]} |" for i, code in enumerate(REASON_PRECEDENCE, start=1)]
    lines += ["", "## Tables de l'entrepôt", "", "| Table | Contenu |", "|---|---|"]
    lines += [f"| `{name}` | {text} |" for name, text in WAREHOUSE.items()]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Génère le dictionnaire de données.")
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "data_dictionary.md")
    out: Path = parser.parse_args(argv).out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(), encoding="utf-8")
    print(f"Écrit : {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
