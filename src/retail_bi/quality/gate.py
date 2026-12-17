"""Evaluate the quality policy and produce the machine-readable ``quality_report.json``.

CRITICAL findings make ``report.passed`` false; the pipeline then raises ``CriticalQualityError``
after the report and the rejected rows have been written, and the warehouse is never touched.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from retail_bi.config import QualityConfig
from retail_bi.money import line_net_cents_reference
from retail_bi.transform.finance import financial_identity_holds

SPOT_CHECK_ROWS = 2_000


class Severity(StrEnum):
    CRITICAL = "CRITICAL"
    WARNING = "WARNING"
    INFO = "INFO"


@dataclass(frozen=True)
class Finding:
    severity: Severity
    check: str
    message: str
    value: float | int | str | None = None
    threshold: float | int | str | None = None


@dataclass
class QualityReport:
    run_id: str
    dataset: str
    reconciliation: dict[str, Any]
    rejected_by_reason: dict[str, int]
    normalized_rows: int
    financials_cents: dict[str, int]
    dimensions: dict[str, dict[str, int]]
    findings: list[Finding] = field(default_factory=list)
    generated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    @property
    def critical(self) -> list[Finding]:
        return [f for f in self.findings if f.severity is Severity.CRITICAL]

    @property
    def passed(self) -> bool:
        return not self.critical

    @property
    def status(self) -> str:
        return "passed" if self.passed else "failed"

    def to_dict(self) -> dict[str, Any]:
        body = asdict(self)
        body["status"] = self.status
        body["findings"] = [{**asdict(f), "severity": f.severity.value} for f in self.findings]
        return body


def _add(report: QualityReport, ok: bool, severity: Severity, check: str, message: str,
         value: float | int | str | None = None, threshold: float | int | str | None = None) -> None:
    if not ok:
        report.findings.append(Finding(severity, check, message, value, threshold))


def evaluate(
    *,
    run_id: str,
    dataset: str,
    raw_lines: int,
    counts: dict[str, int],
    rejected_by_reason: dict[str, int],
    normalized_rows: int,
    fact: pd.DataFrame,
    dims: dict[str, pd.DataFrame],
    dimension_stats: dict[str, dict[str, int]],
    period: tuple[date, date],
    cfg: QualityConfig,
) -> QualityReport:
    raw = int(raw_lines)  # rows actually read from the source, independent of the outcome counts
    recon: dict[str, Any] = {"raw_lines": raw, **counts, "balanced": False}
    net = int(fact["net_revenue_cents"].sum()) if len(fact) else 0
    cost = int(fact["cost_cents"].sum()) if len(fact) else 0
    profit = int(fact["gross_profit_cents"].sum()) if len(fact) else 0
    report = QualityReport(run_id, dataset, recon, rejected_by_reason, normalized_rows,
                           {"net_revenue": net, "cost": cost, "gross_profit": profit}, dimension_stats)

    # --- CRITICAL -----------------------------------------------------------------------------------
    identity = counts["accepted"] + counts["cancelled"] + counts["duplicate_removed"] + counts["rejected"]
    report.reconciliation["balanced"] = identity == raw
    _add(report, identity == raw, Severity.CRITICAL, "reconciliation",
         "raw lines != accepted + cancelled + duplicate_removed + rejected", identity, raw)
    _add(report, len(fact) == counts["accepted"], Severity.CRITICAL, "fact_rows",
         "fact rows differ from accepted count", len(fact), counts["accepted"])
    _add(report, counts["accepted"] > 0, Severity.CRITICAL, "zero_facts", "no accepted sales lines", 0, 1)

    if len(fact):
        _add(report, financial_identity_holds(fact), Severity.CRITICAL, "line_finance",
             "net revenue - cost != gross profit on at least one line")
        _add(report, net - cost == profit, Severity.CRITICAL, "total_finance",
             "aggregate revenue - cost != aggregate profit", net - cost, profit)
        sample = fact.iloc[np.linspace(0, len(fact) - 1, min(SPOT_CHECK_ROWS, len(fact)), dtype=int)]
        ref = [line_net_cents_reference(int(q), int(p), int(d)) for q, p, d in
               zip(sample["quantity"], sample["unit_price_cents"], sample["discount_bp"], strict=True)]
        _add(report, ref == sample["net_revenue_cents"].tolist(), Severity.CRITICAL, "decimal_spot_check",
             "vectorized net revenue differs from the Decimal reference on a sample")
        _add(report, fact["line_id"].is_unique, Severity.CRITICAL, "fact_pk", "duplicate line_id in the fact table")
        start, end = pd.Timestamp(period[0]), pd.Timestamp(period[1])
        in_range = bool(((fact["date"] >= start) & (fact["date"] <= end)).all())
        _add(report, in_range, Severity.CRITICAL, "fact_dates", "fact dates outside the configured period")
        for fk, dim_name, key in (("product_id", "dim_product", "product_id"),
                                  ("customer_id", "dim_customer", "customer_id"),
                                  ("store_id", "dim_store", "store_id")):
            orphans = int((~fact[fk].isin(dims[dim_name][key])).sum())
            _add(report, orphans == 0, Severity.CRITICAL, f"fk_{fk}", f"{orphans} fact rows reference an unknown {fk}",
                 orphans, 0)
    for name, frame in dims.items():
        pk = {"dim_product": "product_id", "dim_customer": "customer_id", "dim_store": "store_id"}.get(name)
        if pk:
            _add(report, frame[pk].is_unique, Severity.CRITICAL, f"{name}_pk", f"duplicate key in {name}")

    reject_rate = counts["rejected"] / raw if raw else 1.0
    _add(report, reject_rate <= cfg.max_reject_rate, Severity.CRITICAL, "reject_rate",
         "rejected share exceeds the stop threshold", round(reject_rate, 4), cfg.max_reject_rate)
    # --- WARNING / INFO -----------------------------------------------------------------------------------
    if reject_rate <= cfg.max_reject_rate:
        _add(report, reject_rate <= cfg.warn_reject_rate, Severity.WARNING, "reject_rate",
             "rejected share above the warning threshold", round(reject_rate, 4), cfg.warn_reject_rate)
    cancel_rate = counts["cancelled"] / raw if raw else 0.0
    _add(report, cfg.cancel_rate_min <= cancel_rate <= cfg.cancel_rate_max, Severity.WARNING, "cancel_rate",
         "cancelled share outside the expected band", round(cancel_rate, 4),
         f"{cfg.cancel_rate_min}-{cfg.cancel_rate_max}")
    report.findings.append(Finding(Severity.INFO, "normalized_rows", "rows fixed by normalization", normalized_rows))
    return report


def write_report(report: QualityReport, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "quality_report.json"
    path.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    return path
