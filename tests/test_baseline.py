import json

from click.testing import CliRunner

import deploy_guard.cli as cli
from deploy_guard.service import apply_baseline, load_baseline, scan_path


def test_load_baseline_reads_findings_from_a_report() -> None:
    findings = load_baseline("examples/demo-report.json")
    assert len(findings) == 25
    assert {"rule_id", "file", "resource", "message"} <= findings[0].keys()


def test_apply_baseline_suppresses_known_findings_and_rescores() -> None:
    report, _ = scan_path("demo", llm_enabled=False)
    assert report["summary"]["score"] == 100
    baseline = [dict(report["findings"][0]), dict(report["findings"][1])]

    apply_baseline(report, baseline)

    assert report["baseline"] == {"suppressed": 2, "total": 25}
    assert len(report["findings"]) == 23
    expected = min(100, sum(f["score_impact"] for f in report["findings"]))
    assert report["summary"]["score"] == expected
    assert report["summary"]["pass"] is (expected < report["summary"]["threshold"])
    expected_breakdown: dict[str, int] = {}
    for finding in report["findings"]:
        expected_breakdown[finding["category"]] = (
            expected_breakdown.get(finding["category"], 0) + finding["score_impact"]
        )
    assert report["breakdown"] == expected_breakdown


def test_apply_baseline_matches_full_identity_only() -> None:
    report, _ = scan_path("demo", llm_enabled=False)
    target = dict(report["findings"][0])
    changed = dict(target, message="a different message")

    apply_baseline(report, [changed])

    assert report["baseline"]["suppressed"] == 0
    assert len(report["findings"]) == 25


def test_scan_cli_baseline_suppresses_demo_findings() -> None:
    result = CliRunner().invoke(
        cli.main,
        [
            "scan",
            "--path",
            "demo",
            "--format",
            "json",
            "--no-llm",
            "--baseline",
            "examples/demo-report.json",
        ],
    )
    assert result.exit_code == 0
    report = json.loads(result.output)
    assert report["findings"] == []
    assert report["summary"]["score"] == 0
    assert report["summary"]["pass"] is True
    assert report["baseline"] == {
        "suppressed": 25,
        "total": 25,
        "file": "examples/demo-report.json",
    }
