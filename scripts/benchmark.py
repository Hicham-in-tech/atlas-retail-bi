"""Benchmark: row-by-row Decimal baseline vs vectorized int64 finance; full vs chunked CSV read.

Task owner: Sara. Usage: ``python scripts/benchmark.py --sizes 50000 250000 --repeat 5 --out reports/benchmark``

Every number written to ``results.json`` / ``results.md`` is measured by this run, on this machine.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import tempfile
import time
import tracemalloc
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from retail_bi.extract.csv_source import CsvExtractor
from retail_bi.money import line_net_cents_reference, net_revenue_cents

ROOT = Path(__file__).resolve().parents[1]


def synthetic_lines(rows: int, seed: int = 2026) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    return (rng.integers(1, 11, rows), rng.integers(100, 1_000_000, rows), rng.integers(0, 3_001, rows))


def baseline(quantity: np.ndarray, price: np.ndarray, discount: np.ndarray) -> int:
    total = 0
    for q, p, d in zip(quantity.tolist(), price.tolist(), discount.tolist(), strict=True):
        total += line_net_cents_reference(q, p, d)
    return total


def vectorized(quantity: np.ndarray, price: np.ndarray, discount: np.ndarray) -> int:
    return int(net_revenue_cents(quantity, price, discount).sum())


def measure(work: Callable[[], object], repeat: int) -> dict[str, float]:
    """One warm-up, then ``repeat`` timed runs; peak traced memory is measured in a separate run."""
    work()
    timings = []
    for _ in range(repeat):
        start = time.perf_counter()
        work()
        timings.append(time.perf_counter() - start)
    tracemalloc.start()
    work()
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return {"median_s": statistics.median(timings), "min_s": min(timings), "peak_mb": peak / 1e6}


def benchmark_finance(rows: int, repeat: int) -> dict[str, object]:
    data = synthetic_lines(rows)
    if baseline(*data) != vectorized(*data):
        raise AssertionError("baseline and vectorized totals differ: the benchmark would be meaningless")
    slow = measure(lambda: baseline(*data), repeat)
    fast = measure(lambda: vectorized(*data), repeat)
    return {"rows": rows, "baseline": slow, "vectorized": fast, "speedup": slow["median_s"] / fast["median_s"]}


def benchmark_csv(rows: int, repeat: int, folder: Path) -> dict[str, object]:
    quantity, price, discount = synthetic_lines(rows)
    path = folder / f"sales_{rows}.csv"
    pd.DataFrame({
        "line_id": [f"L{i:08d}" for i in range(rows)], "order_id": "O0000001", "order_date": "2025-01-01",
        "product_id": "P001", "customer_id": "C0001", "store_id": "S01", "quantity": quantity,
        "unit_price_mad": price / 100, "discount_rate": discount / 10_000, "status": "completed",
    }).to_csv(path, index=False)

    def chunked() -> int:
        return sum(len(chunk) for chunk in CsvExtractor(path, chunksize=20_000).iter_chunks())

    return {"rows": rows, "full": measure(lambda: len(pd.read_csv(path, dtype=str)), repeat),
            "chunked": measure(chunked, repeat)}


def to_markdown(results: dict[str, object]) -> str:
    env: dict[str, str] = results["environment"]  # type: ignore[assignment]
    lines = ["# Benchmark", "", " · ".join(f"{k}: {v}" for k, v in env.items()), "",
             f"Median of {results['repeat']} runs after one warm-up.", "", "## Line revenue", "",
             "| Rows | Decimal loop (s) | Vectorized (s) | Speed-up |", "|---:|---:|---:|---:|"]
    for item in results["finance"]:  # type: ignore[attr-defined]
        lines.append(f"| {item['rows']} | {item['baseline']['median_s']:.4f} | {item['vectorized']['median_s']:.4f} "
                     f"| {item['speedup']:.0f}x |")
    lines += ["", "## CSV reading", "", "| Rows | Full (s) | Full peak (MB) | Chunked (s) | Chunked peak (MB) |",
              "|---:|---:|---:|---:|---:|"]
    for item in results["csv"]:  # type: ignore[attr-defined]
        full, chunked = item["full"], item["chunked"]
        lines.append(f"| {item['rows']} | {full['median_s']:.3f} | {full['peak_mb']:.1f} | {chunked['median_s']:.3f} "
                     f"| {chunked['peak_mb']:.1f} |")
    return "\n".join(lines) + "\n"


def run(sizes: list[int], repeat: int) -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        return {
            "environment": {"machine": platform.machine(), "os": f"{platform.system()} {platform.release()}",
                            "python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__},
            "repeat": repeat,
            "finance": [benchmark_finance(n, repeat) for n in sizes],
            "csv": [benchmark_csv(n, repeat, Path(tmp)) for n in sizes],
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mesures de performance.")
    parser.add_argument("--sizes", type=int, nargs="+", default=[50_000, 250_000])
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "benchmark")
    args = parser.parse_args(argv)
    results = run(args.sizes, args.repeat)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (args.out / "results.md").write_text(to_markdown(results), encoding="utf-8")
    print(to_markdown(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
