"""Display formatting for MAD amounts, percentages and dates (French conventions).

Responsable : **Fatim-Ezzehra** (branche ``fatim-ezzehra``). Tâche Notion : « Formatage ».

Règles (docs/07 §5 et docs/08) :
- ``format_mad(Decimal("1234567.89"))``  → ``"1 234 567,89 MAD"``  (espace insécable fine U+202F
  pour les milliers, virgule décimale)
- ``format_compact_mad(Decimal("1234567.89"))`` → ``"1,23 M MAD"`` ; ``"12,5 k MAD"`` sous le million
- ``format_pct(Decimal("27.634"))`` → ``"27,6 %"`` (1 décimale)
- ``format_count(12345)`` → ``"12 345"``
- ``format_date(date(2026, 3, 1))`` → ``"01/03/2026"``
- Toute valeur ``None`` → ``"N/A"``
Écrire ``tests/unit/test_formatting.py`` avec au moins un test par fonction, y compris les
valeurs négatives (profit négatif : ``"-5,00 MAD"``) et ``None``.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

NA = "N/A"


def format_mad(value: Decimal | None) -> str:
    raise NotImplementedError("Fatim-Ezzehra")


def format_compact_mad(value: Decimal | None) -> str:
    raise NotImplementedError("Fatim-Ezzehra")


def format_pct(value: Decimal | float | None) -> str:
    raise NotImplementedError("Fatim-Ezzehra")


def format_count(value: int | None) -> str:
    raise NotImplementedError("Fatim-Ezzehra")


def format_date(value: date | None) -> str:
    raise NotImplementedError("Fatim-Ezzehra")
