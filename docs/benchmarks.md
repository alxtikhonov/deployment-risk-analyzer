# Performance Benchmarks

## Status

There is no continuous benchmark suite. The results below are a single local,
reproducible measurement taken with the script in
[`scripts/benchmark_scan.py`](../scripts/benchmark_scan.py). They describe only
the bundled demo fixture on one machine and should not be read as general
performance claims for large repositories or for LLM-enabled scans.

## How to reproduce

From the repository root, after installing the project:

```bash
python -m pip install -e ".[dev]"
python scripts/benchmark_scan.py --path demo --iterations 30 --warmup 3
```

The script prints a JSON object containing the environment, fixture summary,
and timing statistics. It measures two modes, both with LLM calls disabled:

- **API scan:** repeated calls to `deploy_guard.service.scan_path("demo",
  llm_enabled=False)` in one Python process.
- **CLI process:** a fresh `python -m deploy_guard scan --path demo --format
  json --output <temporary file> --no-llm` subprocess per iteration, including
  interpreter start-up, import time, scanning, and JSON serialization. The JSON
  written by the CLI is not printed so output size does not dominate the
  measurement.

Warm-up runs are excluded from the statistics. All values are milliseconds and
are rounded to two decimal places. `p95` uses a nearest-rank calculation. The
CLI command exits with code 1 on the demo fixture because its findings fail the
gate; the benchmark accepts exit codes 0 and 1 and raises on any other code.

## Measured run

**Timestamp:** `2026-12-16T08:40:47.184968+00:00`
(2026-12-16 02:40:47 America/Chicago)

**Environment (as reported by the script):**

| Item | Value |
|---|---|
| Python | 3.12.10 |
| Platform | Windows-11-10.0.26300-SP0 |
| Machine | AMD64 |
| Processor | AMD64 Family 26 Model 104 Stepping 0, AuthenticAMD |
| Logical CPU count | 12 |
| Iterations / warm-up | 30 / 3 |
| LLM enabled | false |

**Fixture:** `demo`, detected types `["k8s", "terraform"]`, 25 findings, score
100.

| Mode | Min | Median | Mean | p95 | Max |
|---|---:|---:|---:|---:|---:|
| API scan (`scan_path`) | 15.99 ms | 26.75 ms | 28.26 ms | 45.57 ms | 54.31 ms |
| CLI subprocess (end to end) | 717.56 ms | 1239.65 ms | 1326.11 ms | 3042.00 ms | 3138.50 ms |

Raw statistics as printed by the script:

```json
{
  "api_scan_ms": {
    "min_ms": 15.99,
    "median_ms": 26.75,
    "mean_ms": 28.26,
    "p95_ms": 45.57,
    "max_ms": 54.31
  },
  "cli_process_ms": {
    "min_ms": 717.56,
    "median_ms": 1239.65,
    "mean_ms": 1326.11,
    "p95_ms": 3042.0,
    "max_ms": 3138.5
  }
}
```

## Interpretation and caveats

- The in-process scan of the four-file demo fixture completed in tens of
  milliseconds once Python and the dependencies were loaded.
- The CLI subprocess was dominated by interpreter start-up and environment
  overhead rather than by the rule engine. The run was also noisy (CLI times
  ranged from about 0.7 s to 3.1 s), so the median and p95 are best treated as
  rough local observations. `summary.duration_ms` inside a single report is a
  one-shot measurement and is not a benchmark.
- The fixture is tiny and has no templated Helm rendering, no Terraform plan
  data, and no external provider calls. Rule checks are mostly string and
  parsed-structure scans; performance on large repositories is not measured.
- No memory, throughput, concurrency, cross-platform, or LLM-provider latency
  benchmarks exist. A real network LLM call would add provider latency and cost
  that this script intentionally does not exercise.

Until a larger benchmark suite exists, this document reports only the measured
run above and makes no extrapolated claims.
