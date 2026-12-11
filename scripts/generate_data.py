"""Generate the deterministic Atlas Retail source data.

Usage:  python scripts/generate_data.py --seed 2026 --output data/source [--only clean]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from retail_bi.contracts import DATASETS
from retail_bi.datagen import generate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--output", type=Path, default=Path("data/source"))
    parser.add_argument("--only", choices=DATASETS, action="append",
                        help="dataset(s) to write; default: all three")
    args = parser.parse_args(argv)
    manifest = generate(args.seed, args.output, args.only or DATASETS)
    print(json.dumps(manifest["row_counts"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
