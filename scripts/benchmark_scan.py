"""Repeatable local benchmark for the deploy-guard scan pipeline.

Run from the repository root after installing the project, for example:

    python scripts/benchmark_scan.py --path demo --iterations 30

The script measures two things with LLM calls disabled:

* the Python API (``scan_path``), and
* a full CLI subprocess (interpreter start-up, scan, JSON serialization).

It makes no network calls.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from deploy_guard.service import scan_path


def summarize(samples: list[float]) -> dict[str, float]:
    ordered = sorted(samples)
    p95_index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return {
        "min_ms": round(ordered[0], 2),
        "median_ms": round(statistics.median(ordered), 2),
        "mean_ms": round(statistics.fmean(ordered), 2),
        "p95_ms": round(ordered[p95_index], 2),
        "max_ms": round(ordered[-1], 2),
    }


def benchmark_api(path: str, iterations: int, warmup: int) -> tuple[list[float], dict[str, Any]]:
    report: dict[str, Any] = {}
    for _ in range(warmup):
        report, _ = scan_path(path, llm_enabled=False)
    samples: list[float] = []
    for _ in range(iterations):
        started = time.perf_counter()
        report, _ = scan_path(path, llm_enabled=False)
        samples.append((time.perf_counter() - started) * 1000)
    fixture = {
        "types_detected": report["metadata"]["types_detected"],
        "findings": len(report["findings"]),
        "score": report["summary"]["score"],
    }
    return samples, fixture


def benchmark_cli(path: str, iterations: int, warmup: int) -> list[float]:
    with tempfile.TemporaryDirectory(prefix="deploy-guard-bench-") as temp_dir:
        output_path = Path(temp_dir) / "report.json"
        command = [
            sys.executable,
            "-m",
            "deploy_guard",
            "scan",
            "--path",
            path,
            "--format",
            "json",
            "--output",
            str(output_path),
            "--no-llm",
        ]

        def run_once() -> float:
            started = time.perf_counter()
            completed = subprocess.run(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            elapsed_ms = (time.perf_counter() - started) * 1000
            if completed.returncode not in (0, 1):
                raise RuntimeError(
                    f"CLI exited with unexpected code {completed.returncode}: {completed.stderr.strip()}"
                )
            return elapsed_ms

        for _ in range(warmup):
            run_once()
        return [run_once() for _ in range(iterations)]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--path", default="demo", help="Fixture directory to scan (default: demo).")
    parser.add_argument("--iterations", type=int, default=30, help="Measured runs per mode (default: 30).")
    parser.add_argument("--warmup", type=int, default=3, help="Unmeasured warm-up runs per mode (default: 3).")
    parser.add_argument("--skip-cli", action="store_true", help="Measure only the Python API, not CLI subprocesses.")
    args = parser.parse_args(argv)
    if args.iterations < 1:
        parser.error("--iterations must be at least 1")
    if args.warmup < 0:
        parser.error("--warmup must not be negative")
    if not Path(args.path).is_dir():
        parser.error(f"--path is not a directory: {args.path}")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    api_samples, fixture = benchmark_api(args.path, args.iterations, args.warmup)
    result: dict[str, Any] = {
        "timestamp_utc": datetime.now(tz=UTC).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
        },
        "fixture": {"path": args.path, **fixture},
        "iterations": args.iterations,
        "warmup": args.warmup,
        "llm_enabled": False,
        "api_scan_ms": summarize(api_samples),
    }
    if not args.skip_cli:
        cli_samples = benchmark_cli(args.path, args.iterations, args.warmup)
        result["cli_process_ms"] = summarize(cli_samples)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
