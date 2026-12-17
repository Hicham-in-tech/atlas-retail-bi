# Benchmark

machine: AMD64 · os: Windows 11 · python: 3.12.10 · pandas: 3.1.2 · numpy: 2.5.5

Median of 5 runs after one warm-up.

## Line revenue

| Rows | Decimal loop (s) | Vectorized (s) | Speed-up |
|---:|---:|---:|---:|
| 50000 | 0.0376 | 0.0002 | 218x |
| 250000 | 0.1912 | 0.0034 | 56x |

## CSV reading

| Rows | Full (s) | Full peak (MB) | Chunked (s) | Chunked peak (MB) |
|---:|---:|---:|---:|---:|
| 50000 | 0.046 | 4.5 | 0.050 | 2.4 |
| 250000 | 0.215 | 5.7 | 0.241 | 2.4 |
