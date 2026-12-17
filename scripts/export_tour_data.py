"""Export a compact data cube from the published warehouse and build docs/app-tour.html.

    python scripts/export_tour_data.py            # writes docs/tour-data.json and docs/app-tour.html

The cube has one row per month x store x category x segment (money in centimes) plus one compact row per
order (month, store, segment, category bit-mask, customer) so distinct-order KPIs stay exact under any
filter. The HTML prototype then filters instantly in the browser with the real numbers.
"""

from __future__ import annotations

import json
import sys
from functools import reduce
from operator import or_
from pathlib import Path

from retail_bi.config import load_config
from retail_bi.warehouse.reader import WarehouseReader, read_manifest

DOCS = Path(__file__).resolve().parents[1] / "docs"
CATEGORIES = ["Electronics", "Furniture", "Clothing", "Accessories"]


def build_payload() -> dict[str, object] | None:
    wh = load_config().path("warehouse")
    manifest = read_manifest(wh)
    if manifest is None:
        return None
    with WarehouseReader(wh) as reader:
        view = reader.sales_view()
        quality = reader.quality_report()
    view["month"] = view["date"].dt.strftime("%Y-%m")
    months = sorted(view["month"].unique())
    stores = view[["store_name", "store_city"]].drop_duplicates().sort_values("store_name").values.tolist()
    segments = sorted(view["segment"].unique())
    customers = sorted(view["customer_id"].unique())
    m_idx, s_idx = {m: i for i, m in enumerate(months)}, {s[0]: i for i, s in enumerate(stores)}
    g_idx, c_idx = {g: i for i, g in enumerate(segments)}, {c: i for i, c in enumerate(customers)}

    cube = (view.groupby(["month", "store_name", "category", "segment"])
            .agg(rev=("net_revenue_cents", "sum"), profit=("gross_profit_cents", "sum"), units=("quantity", "sum"))
            .reset_index())
    cube_rows = [[m_idx[r.month], s_idx[r.store_name], CATEGORIES.index(r.category), g_idx[r.segment],
                  int(r.rev), int(r.profit), int(r.units)] for r in cube.itertuples()]

    view["catbit"] = view["category"].map(lambda c: 1 << CATEGORIES.index(c))
    orders = view.groupby("order_id").agg(month=("month", "first"), store=("store_name", "first"),
                                          seg=("segment", "first"), cust=("customer_id", "first"),
                                          mask=("catbit", lambda s: reduce(or_, (int(x) for x in s)))).reset_index()
    order_rows = [[m_idx[r.month], s_idx[r.store], g_idx[r.seg], int(r.mask), c_idx[r.cust]]
                  for r in orders.itertuples()]

    products = (view.groupby(["product_name", "category"])
                .agg(rev=("net_revenue_cents", "sum"), profit=("gross_profit_cents", "sum"), units=("quantity", "sum"))
                .reset_index().sort_values("rev", ascending=False))
    cust = view.groupby(["customer_id", "segment", "customer_city", "customer_name"]).agg(
        rev=("net_revenue_cents", "sum"), orders=("order_id", "nunique")).reset_index()
    top_customers = cust.sort_values("rev", ascending=False).head(10)
    return {
        "manifest": {k: manifest[k] for k in ("snapshot_id", "published_at", "dataset", "row_counts", "totals_cents",
                                               "reconciliation", "warnings")},
        "months": months, "stores": stores, "segments": segments, "categories": CATEGORIES,
        "customer_count": len(customers),
        "cube": cube_rows, "orders": order_rows,
        "products": products.head(60).values.tolist(),
        "top_customers": top_customers[["customer_name", "segment", "customer_city", "rev", "orders"]].values.tolist(),
        "quality": quality,
    }


def main() -> int:
    payload = build_payload()
    if payload is None:
        print("no snapshot published: run `python -m retail_bi run --dev-readers` first", file=sys.stderr)
        return 1
    data = json.dumps(payload, ensure_ascii=False, default=str, separators=(",", ":"))
    (DOCS / "tour-data.json").write_text(data, encoding="utf-8")
    template = (DOCS / "_tour" / "template.html").read_text(encoding="utf-8")
    (DOCS / "app-tour.html").write_text(template.replace("/*__DATA__*/null", data), encoding="utf-8")
    print(f"docs/app-tour.html written ({len(data) // 1024} KB of data)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
