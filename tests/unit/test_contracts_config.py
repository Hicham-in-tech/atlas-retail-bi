from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from retail_bi import contracts
from retail_bi.config import load_config
from retail_bi.contracts import ReasonCode, format_id
from retail_bi.errors import ConfigError


def test_format_id_matches_patterns() -> None:
    cases = {"line_id": ("L", 1), "order_id": ("O", 42), "product_id": ("P", 7),
             "customer_id": ("C", 1000), "store_id": ("S", 8)}
    for column, (prefix, number) in cases.items():
        assert contracts.ID_PATTERNS[column].match(format_id(prefix, number))
    with pytest.raises(ValueError):
        format_id("S", 100)


def test_reason_precedence_order() -> None:
    order = list(contracts.REASON_PRECEDENCE)
    assert order[0] is ReasonCode.EXACT_DUPLICATE
    assert order[-1] is ReasonCode.ORDER_INCOHERENT
    assert order.index(ReasonCode.INVALID_QUANTITY) < order.index(ReasonCode.UNKNOWN_PRODUCT)
    assert len(order) == len(set(order)) == 15


def test_example_config_loads_with_absolute_root() -> None:
    cfg = load_config("config/config.example.toml", environ={})
    assert cfg.project.root == Path.cwd().resolve()
    assert cfg.project.period_start == date(2025, 1, 1)
    assert cfg.path("raw") == Path.cwd().resolve() / "data" / "raw"
    assert cfg.source_dir("clean").name == "clean"


def test_env_and_override_precedence() -> None:
    cfg = load_config(
        "config/config.example.toml",
        environ={"RETAIL_BI__PROJECT__DATASET": "clean", "RETAIL_BI__QUALITY__MAX_REJECT_RATE": "0.2"},
        overrides={"project": {"dataset": "corrupt"}},
    )
    assert cfg.project.dataset == "corrupt"
    assert cfg.quality.max_reject_rate == 0.2


@pytest.mark.parametrize(
    "toml",
    ['[project]\ndataset = "weird"\n', "[nope]\nx = 1\n", "[project]\nunknown = 1\n", "[project\n"],
)
def test_bad_config_raises(tmp_path: Path, toml: str) -> None:
    path = tmp_path / "c.toml"
    path.write_text(toml, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path, environ={})
