import json

from click.testing import CliRunner

import deploy_guard.cli as cli
from deploy_guard.reporting.sarif_report import build_sarif


def _finding(rule_id: str, severity: str, file: str = "demo/k8s/deployment.yaml", **extra):
    finding = {
        "rule_id": rule_id,
        "title": f"{rule_id} title",
        "severity": severity,
        "category": "Kubernetes Security",
        "score_impact": 10,
        "description": f"{rule_id} description",
        "remediation": f"fix {rule_id}",
        "references": ["https://example.com/rule"],
        "file": file,
        "line": None,
        "resource": "insecure-app",
        "message": f"{rule_id} message",
    }
    finding.update(extra)
    return finding


def test_build_sarif_maps_findings_to_rules_and_results() -> None:
    report = {
        "metadata": {"version": "0.1"},
        "findings": [
            _finding("K8S-SEC-001", "high"),
            _finding("K8S-SEC-001", "high", file="demo/k8s/other.yaml"),
            _finding("K8S-SEC-003", "medium", line=12),
            _finding("K8S-SEC-009", "low", file="demo\\tf\\main.tf"),
        ],
    }

    sarif = build_sarif(report)

    assert sarif["version"] == "2.1.0"
    assert sarif["$schema"].endswith("sarif-2.1.0.json")
    run = sarif["runs"][0]
    driver = run["tool"]["driver"]
    assert driver["name"] == "deploy-guard"
    assert driver["version"] == "0.1"

    # rules are deduplicated in first-seen order
    assert [r["id"] for r in driver["rules"]] == [
        "K8S-SEC-001",
        "K8S-SEC-003",
        "K8S-SEC-009",
    ]
    assert driver["rules"][0]["shortDescription"]["text"] == "K8S-SEC-001 title"
    assert driver["rules"][0]["helpUri"] == "https://example.com/rule"
    assert driver["rules"][0]["properties"]["security-severity"] == "8.0"
    assert driver["rules"][1]["properties"]["security-severity"] == "5.5"
    assert driver["rules"][2]["properties"]["security-severity"] == "2.5"

    results = run["results"]
    assert len(results) == 4
    assert [r["ruleIndex"] for r in results] == [0, 0, 1, 2]
    assert [r["level"] for r in results] == ["error", "error", "warning", "note"]
    assert results[0]["message"]["text"] == "K8S-SEC-001 message"

    first_loc = results[0]["locations"][0]["physicalLocation"]
    assert first_loc["artifactLocation"]["uri"] == "demo/k8s/deployment.yaml"
    # a finding without a line gets SARIF's minimum startLine of 1
    assert first_loc["region"]["startLine"] == 1
    assert results[2]["locations"][0]["physicalLocation"]["region"]["startLine"] == 12
    # Windows separators in report paths become URI slashes
    assert results[3]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "demo/tf/main.tf"


def test_build_sarif_with_no_findings_is_valid() -> None:
    sarif = build_sarif({"metadata": {"version": "0.1"}, "findings": []})
    run = sarif["runs"][0]
    assert run["tool"]["driver"]["rules"] == []
    assert run["results"] == []


def test_scan_cli_sarif_output_is_a_valid_sarif_document() -> None:
    result = CliRunner().invoke(
        cli.main, ["scan", "--path", "demo", "--format", "sarif", "--no-llm"]
    )
    # the demo fixture fails the gate, so exit code 1 is expected by design
    assert result.exit_code == 1
    sarif = json.loads(result.output)
    assert sarif["version"] == "2.1.0"
    run = sarif["runs"][0]
    rules = {r["id"]: i for i, r in enumerate(run["tool"]["driver"]["rules"])}
    assert run["results"], "demo scan must produce results"
    for item in run["results"]:
        assert item["ruleId"] in rules
        assert item["ruleIndex"] == rules[item["ruleId"]]
        location = item["locations"][0]["physicalLocation"]
        assert location["artifactLocation"]["uri"]
        assert location["region"]["startLine"] >= 1
