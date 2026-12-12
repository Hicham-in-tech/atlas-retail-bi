"""Alerts, projection, comparison windows, shareable-URL state and export builders (pure functions)."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest
from openpyxl import load_workbook

from retail_bi.analytics.alerts import Thresholds, detect_alerts
from retail_bi.analytics.exports import ReportKpi, build_report_html, build_workbook, to_csv_fr
from retail_bi.analytics.filters import FilterSpec, spec_from_params, spec_to_params
from retail_bi.analytics.forecast import forecast_revenue
from retail_bi.analytics.timeseries import (
    COMPARE_NONE,
    COMPARE_PREVIOUS,
    COMPARE_YEAR,
    comparison_window,
    cumulative_by_day,
    monthly_series,
)


def _lines(rows: list[tuple[str, str, str, int, int]]) -> pd.DataFrame:
    """(date, city, category, revenue_cents, profit_cents) -> a minimal sales frame."""
    frame = pd.DataFrame(rows, columns=["date", "store_city", "category", "net_revenue_cents", "gross_profit_cents"])
    frame["date"] = pd.to_datetime(frame["date"])
    frame["order_id"] = [f"O{i}" for i in range(len(frame))]
    return frame


# --- alerts ---------------------------------------------------------------------------------------

def test_revenue_drop_is_a_warning_and_a_crash_is_critical() -> None:
    before = _lines([("2026-01-05", "Rabat", "Electronics", 100_000, 30_000)])
    drop = _lines([("2026-02-05", "Rabat", "Electronics", 85_000, 25_500), ("2026-02-06", "Fès", "Furniture", 1, 0)])
    crash = _lines([("2026-02-05", "Rabat", "Electronics", 50_000, 15_000), ("2026-02-06", "Fès", "Furniture", 1, 0)])
    assert [a.code for a in detect_alerts(drop, before)][0] == "revenue_drop"
    first = detect_alerts(crash, before)[0]
    assert (first.code, first.severity) == ("revenue_crash", "critical")


def test_no_comparison_silences_variation_alerts() -> None:
    frame = _lines([("2026-02-05", "Rabat", "Electronics", 50_000, 15_000), ("2026-02-06", "Fès", "Furniture", 50_000, 15_000)])
    assert not [a for a in detect_alerts(frame, None) if a.code in {"revenue_drop", "revenue_crash", "margin_drop"}]
    assert detect_alerts(frame.iloc[0:0], None) == []


def test_margin_drop_city_concentration_and_category_floor() -> None:
    before = _lines([("2026-01-05", "Rabat", "Electronics", 100_000, 40_000)])
    now = _lines([("2026-02-05", "Rabat", "Electronics", 100_000, 30_000), ("2026-02-06", "Fès", "Clothing", 10_000, 500)])
    codes = {a.code for a in detect_alerts(now, before)}
    assert {"margin_drop", "city_concentration", "low_category_margin"} <= codes
    quiet = detect_alerts(now, before, thresholds=Thresholds(margin_drop_points=Decimal(50), city_share_pct=Decimal(99),
                                                             category_margin_floor_pct=Decimal(1)))
    assert not {"margin_drop", "city_concentration", "low_category_margin"} & {a.code for a in quiet}


def test_alerts_are_sorted_by_severity_and_flag_partial_month() -> None:
    before = _lines([("2026-01-05", "Rabat", "Electronics", 100_000, 30_000)])
    now = _lines([("2026-02-05", "Rabat", "Electronics", 40_000, 12_000), ("2026-02-06", "Fès", "Furniture", 40_000, 12_000)])
    alerts = detect_alerts(now, before, last_month_partial=True)
    order = {"critical": 0, "warning": 1, "info": 2}
    assert [order[a.severity] for a in alerts] == sorted(order[a.severity] for a in alerts)
    assert alerts[-1].code == "partial_month"


# --- projection -----------------------------------------------------------------------------------

def _series(values: list[int], partial_last: bool = False) -> pd.DataFrame:
    months = pd.period_range("2025-01", periods=len(values), freq="M")
    return pd.DataFrame({"month": months, "net_revenue_cents": values, "gross_profit_cents": 0, "orders": 1,
                         "partial": [False] * (len(values) - 1) + [partial_last], "mom_pct": None})


def test_forecast_needs_enough_complete_months() -> None:
    assert forecast_revenue(_series([100] * 5)) is None
    assert forecast_revenue(_series([100] * 6, partial_last=True)) is None  # only 5 complete


def test_forecast_continues_a_perfect_trend_with_a_tight_band() -> None:
    out = forecast_revenue(_series([1000 + 100 * i for i in range(12)]))
    assert out is not None
    assert list(out["forecast_cents"]) == [2200, 2300, 2400]
    assert (out["low_cents"] == out["high_cents"]).all()  # no noise -> no spread
    assert list(out["month"].astype(str)) == ["2026-01", "2026-02", "2026-03"]


def test_forecast_band_widens_with_noise_and_never_goes_negative() -> None:
    noisy = [100, 900, 50, 800, 20, 700, 10, 600]
    out = forecast_revenue(_series(noisy))
    assert out is not None
    assert (out["high_cents"] > out["low_cents"]).all() and (out["low_cents"] >= 0).all()


# --- comparison windows ----------------------------------------------------------------------------

def test_comparison_windows() -> None:
    start, end = date(2026, 3, 1), date(2026, 3, 31)
    assert comparison_window(COMPARE_PREVIOUS, start, end) == (date(2026, 1, 29), date(2026, 2, 28))
    assert comparison_window(COMPARE_YEAR, start, end) == (date(2025, 3, 1), date(2025, 3, 31))
    assert comparison_window(COMPARE_NONE, start, end) is None
    assert comparison_window(COMPARE_YEAR, date(2024, 2, 29), date(2024, 2, 29)) == (date(2023, 2, 28), date(2023, 2, 28))


def test_cumulative_by_day_fills_empty_days_and_carries_the_total() -> None:
    frame = _lines([("2026-03-01", "Rabat", "Electronics", 100, 0), ("2026-03-03", "Rabat", "Electronics", 50, 0)])
    out = cumulative_by_day(frame, date(2026, 3, 1), date(2026, 3, 4))
    assert list(out["cumulative_cents"]) == [100, 100, 150, 150]
    assert list(cumulative_by_day(frame.iloc[0:0], date(2026, 3, 1), date(2026, 3, 2))["cumulative_cents"]) == [0, 0]


# --- shareable URL ---------------------------------------------------------------------------------

def test_filter_params_round_trip() -> None:
    spec = FilterSpec(date(2025, 3, 1), date(2026, 1, 31), frozenset({"Rabat", "Fès"}), frozenset({"Furniture"}), frozenset())
    assert spec_from_params(spec_to_params(spec), date(2025, 1, 1), date(2026, 11, 30)) == spec


@pytest.mark.parametrize("params", [{}, {"du": "garbage", "au": "2026-13-45"}, {"du": "2027-01-01", "au": "2025-01-01"}])
def test_bad_url_parameters_fall_back_to_the_full_range(params: dict[str, str]) -> None:
    spec = spec_from_params(params, date(2025, 1, 1), date(2026, 11, 30))
    assert (spec.date_from, spec.date_to) == (date(2025, 1, 1), date(2026, 11, 30))


def test_url_dates_are_clipped_to_the_data_range() -> None:
    spec = spec_from_params({"du": "2020-01-01", "au": "2030-01-01"}, date(2025, 1, 1), date(2026, 11, 30))
    assert (spec.date_from, spec.date_to) == (date(2025, 1, 1), date(2026, 11, 30))


# --- exports ---------------------------------------------------------------------------------------

def test_csv_is_excel_french() -> None:
    raw = to_csv_fr(pd.DataFrame({"Ville": ["Fès"], "CA (MAD)": [1234.5]}))
    assert raw.startswith(b"\xef\xbb\xbf")
    assert raw.decode("utf-8-sig").splitlines() == ["Ville;CA (MAD)", "Fès;1234,5"]

def test_workbook_has_readme_and_one_sheet_per_table_with_native_numbers() -> None:
    book = build_workbook({"Villes": pd.DataFrame({"Ville": ["Rabat"], "CA (MAD)": [10.5]}), "x" * 40: pd.DataFrame({"a": [1]})},
                          [("Période", "01/01/2026")])
    wb = load_workbook(io.BytesIO(book))
    assert wb.sheetnames[0] == "Lisez-moi" and "Villes" in wb.sheetnames and all(len(n) <= 31 for n in wb.sheetnames)
    assert wb["Villes"]["B2"].value == 10.5 and wb["Villes"].freeze_panes == "A2"


def test_report_is_accessible_and_escapes_untrusted_text() -> None:
    html = build_report_html(
        title="Rapport", scope="Période <script>x</script>", generated="01/01/2026", snapshot="s1",
        kpis=[ReportKpi("CA", "1 M MAD", None)], alerts=[("critical", "Chute", "-30 %")], takeaways=["<b>Ok</b>"],
        tables={"Villes": pd.DataFrame({"Ville": ["<img>"], "CA": [1]})})
    assert "<html lang='fr'>" in html and "<caption>Villes</caption>" in html and 'scope="col"' in html
    assert "<script>" not in html and "&lt;img&gt;" in html
    assert "Critique" in html and "Pas de période comparable" in html


def test_monthly_series_still_flags_partial_months() -> None:
    frame = _lines([("2026-01-15", "Rabat", "Electronics", 100, 10)])
    assert bool(monthly_series(frame, date(2026, 1, 10), date(2026, 1, 31))["partial"].iloc[0])
