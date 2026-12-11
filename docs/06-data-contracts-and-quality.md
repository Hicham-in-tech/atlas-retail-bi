# Atlas Retail BI - data contracts, anomaly manifest and quality policy

This is the **single source of truth** for identifiers, schemas, anomalies, rejection reasons and quality thresholds. Code mirrors it in `src/retail_bi/contracts.py`; if the two disagree, fix one of them in the same commit. Every decision below is final for implementation unless a team ADR (see `04-...`) changes it.

---

## 1. Generator scenario (what the synthetic world looks like)

| Parameter | Value | Notes |
|---|---|---|
| Seed | `2026` | `numpy.random.default_rng(seed)`. One RNG, created once, passed explicitly; never use the global `np.random`/`random` state. |
| Period | 2025-01-01 → 2026-11-30 inclusive | 699 days, 23 full calendar months. |
| Stores | 8 (2 per city) | Agadir, Casablanca, Marrakech, Rabat. |
| Products | 100 | Electronics 30, Furniture 20, Clothing 30, Accessories 20. |
| Customers | 1,000 | Synthetic names only. |
| Orders | 24,000 (default `--orders`) | Lines per order = `1 + Poisson(1.5)`, capped at 8 → ≈ 60,000 lines. |
| Cancelled orders | ≈ 4 % of orders | Whole order cancelled (all lines share status). |
| Scale mode | `--orders 100000` → ≈ 250,000 lines | Used only for the benchmark (`data/bench/`). |

The generator **asserts** the brief's minimums after generation (≥ 50,000 lines, ≥ 15,000 orders, 100 products, 1,000 customers, 8 stores, full date coverage) and exits non-zero if any fails.

### Planted business patterns (so the dashboard has real stories to find)

The generator deliberately encodes these patterns so the team can show evidence-based insights. **The report must say they were planted by the generator** and that the dashboard rediscovered them. Do not present them as real Moroccan retail facts.

| # | Pattern | Mechanism |
|---|---|---|
| P1 | November peak (Black-Friday style) with deeper discounts and **lower margin** | Nov demand ×1.6, discount probability ↑ |
| P2 | Ramadan / Eid uplift for Clothing (Mar 2025, Feb–Mar 2026) | Category-month multiplier |
| P3 | Casablanca ≈ 35 % of revenue; Agadir grows faster in 2026 | Store weights + 2026 growth multiplier for Agadir stores |
| P4 | 3 high-volume Accessories with margin < 5 % and 2 loss-making Electronics accessories | Cost set close to / above typical net price |
| P5 | Corporate segment has the highest AOV (larger Furniture quantities) | Segment-specific quantity distribution |
| P6 | Store `S06` closed for renovation in **August 2026** | Zero orders for S06 that month, i.e. a **verified zero**, not missing data |
| P7 | ~70 % of customers buy in their home city | Distinguishes customer residence from store city |

---

## 2. Identifiers

| Entity | Format | Example | Rule |
|---|---|---|---|
| Store | `S` + 2 digits | `S01` | S01–S08 |
| Product | `P` + 3 digits | `P001` | P001–P100 |
| Customer | `C` + 4 digits | `C0001` | C0001–C1000 |
| Order | `O` + 7 digits | `O0000001` | Sequential in chronological order |
| Line | `L` + 8 digits | `L00000001` | Sequential, globally unique in the clean set |
| Date key | `YYYYMMDD` integer | `20250314` | `dim_date.date_id` |
| Run | `YYYYMMDDTHHMMSSZ-<6 hex>` | `20261211T060000Z-a1b2c3` | UTC start time + random suffix |

Normalization makes IDs canonical: `strip()`, upper-case the prefix letter, and keep zero-padding. ` p001 ` becomes `P001`. An ID that fails the regex after normalization is **invalid**, not unknown.

---

## 3. Source data dictionary

All sources are generated as three datasets with identical file names:

* `data/source/clean/` is the uncorrupted reference (brief requirement) and the base for tests.
* `data/source/dirty/` is clean data plus the anomalies in §4. It is the **default** dataset for the real warehouse and the demo.
* `data/source/corrupt/` is dirty data with ~15 % of sales lines given `INVALID_QUANTITY`. It exists only to demonstrate a **controlled failure**: the reject rate exceeds 10 %, so the gate stops publication and the previous snapshot survives.

Each `data/source/<dataset>/_manifest.json` records the seed, generator version, row counts and a SHA-256 of each table's **canonical CSV** (sorted, normalized). Excel/SQLite bytes are not hashed because they embed timestamps.

### 3.1 `sales.csv` (CSV, UTF-8, comma, header, ISO dates)

| Column | Type (after parsing) | Constraint |
|---|---|---|
| `line_id` | str | PK, regex `^L\d{8}$` |
| `order_id` | str | regex `^O\d{7}$`; all lines of an order share `order_date`, `customer_id`, `store_id`, `status` |
| `order_date` | date | ISO `YYYY-MM-DD`, inside the period |
| `product_id` | str | FK → products |
| `customer_id` | str | FK → customers |
| `store_id` | str | FK → stores |
| `quantity` | int | integer ≥ 1 |
| `unit_price_mad` | decimal(12,2) | ≥ 0, at most 2 decimals |
| `discount_rate` | decimal(4,2) | 0 ≤ d < 1, **2 decimals exactly** (stored internally as basis points) |
| `status` | enum | `completed` \| `cancelled` (case-insensitive on input) |

Extractors read every CSV column **as string** (`dtype=str, keep_default_na=False`). Typing is the transform stage's job, so `"2.5"`, `"two"` and `""` reach the quality rules instead of crashing the reader.

### 3.2 `products.xlsx` (sheet `products`)

| Column | Type | Constraint |
|---|---|---|
| `product_id` | str | PK |
| `product_name` | str | non-empty |
| `category` | enum | `Electronics`, `Furniture`, `Clothing`, `Accessories` (normalized to title case) |
| `unit_cost_mad` | decimal(12,2) | ≥ 0; constant for the whole period |

### 3.3 `customers.sqlite` (table `customers`)

| Column | Type | Constraint |
|---|---|---|
| `customer_id` | str | PK |
| `customer_name` | str | synthetic (first + last name drawn from fixed lists) |
| `segment` | enum | `Consumer` (≈70 %), `Small Business` (≈20 %), `Corporate` (≈10 %) |
| `city` | str | **residence**; store cities + Fès, Tanger, Meknès, Kénitra, Essaouira, Tiznit |

### 3.4 Stores API (`GET http://127.0.0.1:8000/api/v1/stores`)

Response body:

```json
{ "data": [ {"store_id": "S01", "store_name": "Atlas Agadir Talborjt", "city": "Agadir", "region": "Souss-Massa"} ],
  "meta": {"dataset": "dirty", "count": 8, "generated_with_seed": 2026} }
```

| store_id | store_name | city | region |
|---|---|---|---|
| S01 | Atlas Agadir Talborjt | Agadir | Souss-Massa |
| S02 | Atlas Agadir Marina | Agadir | Souss-Massa |
| S03 | Atlas Casablanca Maarif | Casablanca | Casablanca-Settat |
| S04 | Atlas Casablanca Sidi Maarouf | Casablanca | Casablanca-Settat |
| S05 | Atlas Marrakech Gueliz | Marrakech | Marrakech-Safi |
| S06 | Atlas Marrakech Daoudiate | Marrakech | Marrakech-Safi |
| S07 | Atlas Rabat Agdal | Rabat | Rabat-Salé-Kénitra |
| S08 | Atlas Rabat Hay Riad | Rabat | Rabat-Salé-Kénitra |

Other endpoints: `GET /health` returns `{"status":"ok"}`. Server flags for reliability demos: `--dataset clean|dirty`, `--fail-first N` returns HTTP 503 for the first N requests (shows retry), and `--delay S` sleeps before responding (shows timeout).

---

## 4. Dirty dataset: anomaly manifest

`data/source/dirty/anomaly_manifest.json` lists each anomaly with code, description, **expected count**, the affected IDs, and the expected pipeline outcome. Targets are sampled **without replacement from disjoint row sets**, so every corrupted row carries exactly one anomaly and the expected counts are exact.

### 4.1 Sales anomalies

| Code | Injection | Count | Expected outcome |
|---|---|---:|---|
| A01 `EXACT_DUPLICATE` | Append an exact copy of a clean row | +300 rows | 300 `duplicate_removed` |
| A02 `KEY_CONFLICT` | Append a row reusing an existing `line_id` with a different `quantity` | +100 rows | **200 rejected** (both versions quarantined; no winner is picked) |
| A03 `MISSING_DATE` | Blank `order_date` | 150 | rejected |
| A04 `INVALID_DATE` | `2025-02-30`, `31/12/2025`, `n/a` | 50 | rejected |
| A05 `DATE_OUT_OF_RANGE` | `2024-12-31`, `2027-01-15` | 30 | rejected |
| A06 `INVALID_QUANTITY` | `0`, `-2`, `2.5`, `two` | 200 | rejected |
| A07 `INVALID_PRICE` | negative or blank | 50 | rejected |
| A08 `INVALID_DISCOUNT` | `-0.10`, `1.50`, `abc`, `0.125` (3 decimals) | 150 | rejected |
| A09 `INVALID_STATUS` | `shipped`, blank | 40 | rejected |
| A10 `UNKNOWN_PRODUCT` | `P999` | 100 | rejected |
| A11 `UNKNOWN_CUSTOMER` | `C9999` | 100 | rejected |
| A12 `UNKNOWN_STORE` | `S99` | 50 | rejected |
| A13 `ORDER_INCOHERENT` | In 40 multi-line orders, one line gets a different valid `store_id` | 40 orders | **all lines of those orders** rejected (exact line count is written in the manifest) |
| N01 format noise | Padded / lower-case IDs, `" Completed"`, `COMPLETED` | 500 | **normalized and accepted**, not rejected; counted as `normalized_rows` |

### 4.2 Dimension anomalies (mild by design)

| Source | Injection | Expected outcome |
|---|---|---|
| products | 15 category labels with wrong case or whitespace; 1 exact duplicate row | normalized; duplicate removed |
| customers | 20 segment labels with wrong case; 1 exact duplicate row | normalized; duplicate removed |
| stores | 1 lower-case city; 1 padded region | normalized |

Dimension **key conflicts** (same `product_id`, different payload) are covered by unit-test fixtures only. Policy: quarantine every version of that key, and sales lines that reference it then fail as `UNKNOWN_PRODUCT` (reason detail `dimension_key_quarantined`).

---

## 5. Record outcomes and reason-code precedence

Each raw sales line ends in **exactly one** outcome. The rules are evaluated in this order and the **first** failure becomes `reason_code`. All failures are also kept in `all_reasons` (pipe-joined) for diagnosis.

| Step | Reason code | Outcome |
|---:|---|---|
| 1 | `EXACT_DUPLICATE` | `duplicate_removed` (first occurrence kept) |
| 2 | `KEY_CONFLICT` | `rejected` (every row with that `line_id`) |
| 3 | `MISSING_REQUIRED` (blank ID column only) / `INVALID_ID_FORMAT` | `rejected` |

_A blank date, quantity, price, discount or status is not `MISSING_REQUIRED`: it takes its own specific code below (`MISSING_DATE`, `INVALID_QUANTITY` ...)._

| 4 | `MISSING_DATE` → `INVALID_DATE` → `DATE_OUT_OF_RANGE` | `rejected` |
| 5 | `INVALID_QUANTITY` | `rejected` |
| 6 | `INVALID_PRICE` | `rejected` |
| 7 | `INVALID_DISCOUNT` | `rejected` |
| 8 | `INVALID_STATUS` | `rejected` |
| 9 | `UNKNOWN_PRODUCT` → `UNKNOWN_CUSTOMER` → `UNKNOWN_STORE` | `rejected` |
| 10 | `ORDER_INCOHERENT` (checked only among rows that passed steps 1–9) | `rejected` (all surviving lines of the order) |
| 11 | status = `cancelled` | `cancelled` (valid, reported, excluded from facts) |
| 12 | otherwise | `accepted` → `fact_sales` |

**Reconciliation identity (critical):**

```text
raw_lines == accepted + cancelled + duplicate_removed + rejected
```

For the default dirty run: `raw_lines = N_clean + 400`, `duplicate_removed = 300`, and `rejected = 1,120 + lines(A13)`. The generator writes the expected `accepted`, `cancelled` and `rejected` counts plus the expected accepted revenue, cost and profit in centimes (`expected_outcomes.json`). It computes them independently, row by row with `Decimal`. This is the **test oracle**: the vectorized pipeline must match it to the centime.

---

## 6. Money policy

* Parse money strings with `Decimal(str)`, never `float`. Store **integer centimes** (`int64`).
* Discount is held as **basis points**: `bp = round(d × 10000)` (integer). Inputs with more than 2 decimals are rejected (A08).
* Line formulas, all integer and vectorized in NumPy:

```text
gross_c   = quantity * unit_price_c
net_c     = (gross_c * (10000 - discount_bp) + 5000) // 10000     # half-up, valid because all terms >= 0
cost_c    = quantity * unit_cost_c                                  # unit cost copied onto the line
profit_c  = net_c - cost_c                                          # may be negative (loss-making lines)
```

* Overflow bound: quantity ≤ 1,000 × price ≤ 10,000,000 c × 10,000 = 1e14 < 9.2e18 (int64). The quality gate asserts these bounds.
* Warehouse stores `*_cents BIGINT` as the source of truth and also exposes the required `DECIMAL(18,2)` MAD columns (`net_revenue`, `cost`, `gross_profit`, `unit_price_mad`, `unit_cost_mad`). A check asserts `SUM(mad) * 100 = SUM(cents)`.
* Display only: format at the edge (`12 345,67 MAD`), never round intermediate aggregates.

---

## 7. Quality gate policy

| Severity | Check | Behavior |
|---|---|---|
| **CRITICAL** | Source missing, unreadable, or missing a required column | Stop before transform (`SourceSchemaError`) |
| **CRITICAL** | Reconciliation identity fails | Stop; nothing published |
| **CRITICAL** | Line financial identity `net - cost != profit`, or the aggregate totals do not equal the sum over accepted lines | Stop |
| **CRITICAL** | Any fact FK unresolved after transform, or a duplicate PK in a fact or dimension | Stop (would be a pipeline bug) |
| **CRITICAL** | `rejected / raw_lines > 10 %` (`quality.max_reject_rate`) | Stop |
| **CRITICAL** | Zero accepted facts | Stop |
| WARNING | `rejected / raw_lines > 2 %` (`quality.warn_reject_rate`) | Publish and flag on the dashboard |
| WARNING | Cancelled rate outside 1–10 % | Publish and flag |
| INFO | normalized rows, per-reason counts | Report |

A CRITICAL finding raises `CriticalQualityError`, writes the report with `status: "failed"`, and **does not touch** `warehouse/current.json`.

### 7.1 `quality_report.json` (per run, `data/rejected/<run_id>/`)

```json
{
  "run_id": "20261211T060000Z-a1b2c3", "dataset": "dirty", "status": "passed",
  "reconciliation": {"raw_lines": 60400, "accepted": 56486, "cancelled": 2390,
                     "duplicate_removed": 300, "rejected": 1224, "balanced": true},
  "rejected_by_reason": {"KEY_CONFLICT": 200, "MISSING_DATE": 150, "...": 0},
  "normalized_rows": 500,
  "financials_cents": {"net_revenue": 0, "cost": 0, "gross_profit": 0},
  "findings": [{"severity": "WARNING", "check": "reject_rate", "value": 0.0203, "threshold": 0.02}],
  "dimensions": {"dim_product": {"raw": 101, "accepted": 100, "duplicate_removed": 1, "rejected": 0}}
}
```

(The numbers above are **illustrative only**. Real values come from the run.) Rejected rows are saved as `rejected_sales.parquet` with `source_row_number`, the original string fields, `reason_code`, `all_reasons`, and `run_id`.

---

## 8. Warehouse snapshot manifest

`warehouse/current.json`: replaced atomically (`os.replace`) only after staging validation passes.

```json
{
  "snapshot_id": "20261211T060000Z-a1b2c3",
  "db_path": "warehouse/versions/atlas_20261211T060000Z-a1b2c3.duckdb",
  "published_at": "2026-12-11T06:00:42Z",
  "dataset": "dirty",
  "row_counts": {"fact_sales": 56486, "dim_date": 699, "dim_product": 100, "dim_customer": 1000, "dim_store": 8},
  "totals_cents": {"net_revenue": 0, "cost": 0, "gross_profit": 0},
  "fact_content_sha256": "…",
  "coverage": {"start": "2025-01-01", "end": "2026-11-30"},
  "quality_report": "data/rejected/20261211T060000Z-a1b2c3/quality_report.json"
}
```

`warehouse/publications.jsonl` appends one line per publish (history and rollback). `fact_content_sha256` is the hash of the fact sorted by `line_id`. Two runs on identical input must produce **the same hash**, which is the idempotency proof.
