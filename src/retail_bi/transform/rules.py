"""Row-level validation rules, registered with the ``@rule`` decorator (ADR-10).

Each rule receives the NORMALIZED sales frame and returns a boolean mask: ``True`` marks a violation.
The registry maps a ``ReasonCode`` to its rule; ``classify`` applies them in precedence order.
Dimension-key rules (UNKNOWN_*) read the valid key sets from ``RuleContext``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import numpy as np
import numpy.typing as npt
import pandas as pd

from retail_bi.contracts import ID_PATTERNS, MAX_QUANTITY, MAX_UNIT_PRICE_CENTS, ReasonCode, Status
from retail_bi.money import parse_cents, parse_discount_bp
from retail_bi.transform.normalize import ID_COLUMNS

BoolArray = npt.NDArray[np.bool_]
RuleFn = Callable[[pd.DataFrame, "RuleContext"], BoolArray]

_VALID_STATUSES = frozenset(s.value for s in Status)


@dataclass(frozen=True, slots=True)
class RuleContext:
    product_ids: frozenset[str]
    customer_ids: frozenset[str]
    store_ids: frozenset[str]
    period_start: date
    period_end: date


RULES: dict[ReasonCode, RuleFn] = {}


def rule(code: ReasonCode) -> Callable[[RuleFn], RuleFn]:
    """Register ``fn`` as the rule that detects ``code``."""

    def decorator(fn: RuleFn) -> RuleFn:
        if code in RULES:
            raise ValueError(f"rule for {code} registered twice")
        RULES[code] = fn
        return fn

    return decorator


def _mask(series: pd.Series) -> BoolArray:
    return series.fillna(False).to_numpy(dtype=bool)


def _parsed_dates(frame: pd.DataFrame) -> pd.Series:
    """ISO ``YYYY-MM-DD`` only; anything else (blank, 31/12/2025, 2025-02-30) becomes NaT."""
    text = frame["order_date"]
    shaped = text.str.fullmatch(r"\d{4}-\d{2}-\d{2}").fillna(False)
    return pd.to_datetime(text.where(shaped), format="%Y-%m-%d", errors="coerce")


@rule(ReasonCode.MISSING_REQUIRED)
def _missing_required(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    blank = np.zeros(len(frame), dtype=bool)
    for col in ID_COLUMNS:
        blank |= (frame[col] == "").to_numpy()
    return blank


@rule(ReasonCode.INVALID_ID_FORMAT)
def _invalid_id_format(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    bad = np.zeros(len(frame), dtype=bool)
    for col in ID_COLUMNS:
        present = frame[col] != ""
        ok = frame[col].str.fullmatch(ID_PATTERNS[col].pattern).fillna(False)
        bad |= _mask(present & ~ok)
    return bad


@rule(ReasonCode.MISSING_DATE)
def _missing_date(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    return _mask(frame["order_date"] == "")


@rule(ReasonCode.INVALID_DATE)
def _invalid_date(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    return _mask((frame["order_date"] != "") & _parsed_dates(frame).isna())


@rule(ReasonCode.DATE_OUT_OF_RANGE)
def _date_out_of_range(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    parsed = _parsed_dates(frame)
    outside = (parsed < pd.Timestamp(ctx.period_start)) | (parsed > pd.Timestamp(ctx.period_end))
    return _mask(parsed.notna() & outside)


@rule(ReasonCode.INVALID_QUANTITY)
def _invalid_quantity(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    text = frame["quantity"]
    digits = text.str.fullmatch(r"\d{1,6}").fillna(False)
    value = pd.to_numeric(text.where(digits), errors="coerce")
    return _mask(~digits | (value < 1) | (value > MAX_QUANTITY))


@rule(ReasonCode.INVALID_PRICE)
def _invalid_price(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    cents, valid = parse_cents(frame["unit_price_mad"])
    return ~valid | (cents > MAX_UNIT_PRICE_CENTS)


@rule(ReasonCode.INVALID_DISCOUNT)
def _invalid_discount(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    _bp, valid = parse_discount_bp(frame["discount_rate"])
    return ~valid


@rule(ReasonCode.INVALID_STATUS)
def _invalid_status(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    return _mask(~frame["status"].isin(_VALID_STATUSES))


@rule(ReasonCode.UNKNOWN_PRODUCT)
def _unknown_product(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    return _mask(~frame["product_id"].isin(ctx.product_ids))


@rule(ReasonCode.UNKNOWN_CUSTOMER)
def _unknown_customer(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    return _mask(~frame["customer_id"].isin(ctx.customer_ids))


@rule(ReasonCode.UNKNOWN_STORE)
def _unknown_store(frame: pd.DataFrame, ctx: RuleContext) -> BoolArray:
    return _mask(~frame["store_id"].isin(ctx.store_ids))
