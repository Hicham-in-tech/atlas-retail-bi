"""Threshold alerts ("Signaux") for the executive page.

Pure functions: they receive the filtered fact view, the same view for the comparison window and the
monthly series, and return ordered :class:`Alert` objects. Thresholds are explicit and visible in the UI,
so an alert is never a black box. A rule that cannot be evaluated (no comparison window, zero base)
stays silent instead of guessing.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

import pandas as pd

Severity = Literal["critical", "warning", "info"]
_ORDER = {"critical": 0, "warning": 1, "info": 2}


@dataclass(frozen=True, slots=True)
class Thresholds:
    revenue_drop_pct: Decimal = Decimal(10)  # warning when revenue falls by at least this much vs comparison
    revenue_crash_pct: Decimal = Decimal(25)  # critical beyond this
    margin_drop_points: Decimal = Decimal(2)  # warning when margin rate loses at least this many points
    city_share_pct: Decimal = Decimal(40)  # info when one city carries at least this share of revenue
    category_margin_floor_pct: Decimal = Decimal(20)  # warning when a category margin is below this rate


@dataclass(frozen=True, slots=True)
class Alert:
    code: str
    severity: Severity
    title: str
    detail: str


def _revenue(frame: pd.DataFrame) -> int:
    return int(frame["net_revenue_cents"].sum()) if len(frame) else 0


def _margin_pct(frame: pd.DataFrame) -> Decimal | None:
    revenue = _revenue(frame)
    if revenue <= 0:
        return None
    return Decimal(int(frame["gross_profit_cents"].sum())) * 100 / Decimal(revenue)


def _fmt(value: Decimal) -> str:
    return f"{value:.1f}".replace(".", ",")


def detect_alerts(frame: pd.DataFrame, comparison: pd.DataFrame | None, last_month_partial: bool = False,
                  thresholds: Thresholds | None = None) -> list[Alert]:
    """Alerts for the current selection, most severe first. ``comparison`` is ``None`` when no window applies."""
    t = thresholds or Thresholds()
    alerts: list[Alert] = []
    if frame.empty:
        return alerts

    if comparison is not None and _revenue(comparison) > 0:
        now, before = _revenue(frame), _revenue(comparison)
        change = Decimal(now - before) * 100 / Decimal(before)
        if change <= -t.revenue_crash_pct:
            alerts.append(Alert("revenue_crash", "critical", "Chute du chiffre d'affaires",
                                f"{_fmt(change)} % par rapport à la période de comparaison (seuil critique : -{_fmt(t.revenue_crash_pct)} %)."))
        elif change <= -t.revenue_drop_pct:
            alerts.append(Alert("revenue_drop", "warning", "Chiffre d'affaires en baisse",
                                f"{_fmt(change)} % par rapport à la période de comparaison (seuil : -{_fmt(t.revenue_drop_pct)} %)."))
        margin_now, margin_before = _margin_pct(frame), _margin_pct(comparison)
        if margin_now is not None and margin_before is not None and margin_before - margin_now >= t.margin_drop_points:
            alerts.append(Alert("margin_drop", "warning", "Le taux de marge recule",
                                f"{_fmt(margin_now)} % contre {_fmt(margin_before)} % "
                                f"({_fmt(margin_now - margin_before)} points ; seuil : -{_fmt(t.margin_drop_points)} points)."))

    cities = frame.groupby("store_city")["net_revenue_cents"].sum().sort_values(ascending=False)
    total = int(cities.sum())
    if total > 0 and len(cities) >= 2:
        share = Decimal(int(cities.iloc[0])) * 100 / Decimal(total)
        if share >= t.city_share_pct:
            alerts.append(Alert("city_concentration", "info", "Dépendance à une ville",
                                f"{cities.index[0]} réalise {_fmt(share)} % du chiffre d'affaires (seuil : {_fmt(t.city_share_pct)} %)."))

    by_cat = frame.groupby("category")[["net_revenue_cents", "gross_profit_cents"]].sum()
    for category, row in by_cat[by_cat["net_revenue_cents"] > 0].iterrows():
        rate = Decimal(int(row["gross_profit_cents"])) * 100 / Decimal(int(row["net_revenue_cents"]))
        if rate < t.category_margin_floor_pct:
            alerts.append(Alert("low_category_margin", "warning", f"Marge faible : {category}",
                                f"Taux de marge de {_fmt(rate)} % (plancher : {_fmt(t.category_margin_floor_pct)} %).", ))

    loss_lines = int((frame["gross_profit_cents"] < 0).sum())
    if loss_lines:
        share_lines = Decimal(loss_lines) * 100 / Decimal(len(frame))
        if share_lines >= Decimal(5):
            alerts.append(Alert("loss_lines", "warning", "Ventes à marge négative",
                                f"{loss_lines} lignes ({_fmt(share_lines)} %) sont vendues sous leur coût."))
        else:
            alerts.append(Alert("loss_lines", "info", "Ventes à marge négative",
                                f"{loss_lines} lignes ({_fmt(share_lines)} %) sont vendues sous leur coût."))

    if last_month_partial:
        alerts.append(Alert("partial_month", "info", "Dernier mois incomplet",
                            "Le dernier mois n'est pas couvert en entier : il est exclu de la croissance mensuelle."))
    return sorted(alerts, key=lambda a: _ORDER[a.severity])
