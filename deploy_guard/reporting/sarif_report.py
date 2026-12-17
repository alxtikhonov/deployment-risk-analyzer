from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_VERSION = "2.1.0"

_LEVEL_BY_SEVERITY = {
    "critical": "error",
    "high": "error",
    "medium": "warning",
    "low": "note",
}

# GitHub code scanning reads this property to pick the alert severity
# (CVSS-like 0.1-10.0 scale).
_SECURITY_SEVERITY = {
    "critical": "9.5",
    "high": "8.0",
    "medium": "5.5",
    "low": "2.5",
}


def _uri(path: str) -> str:
    return path.replace("\\", "/")


def build_sarif(report: dict[str, Any]) -> dict[str, Any]:
    """Convert a deploy-guard report dictionary into a SARIF 2.1.0 document."""
    findings = report.get("findings", [])
    rule_index: dict[str, int] = {}
    rules: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []

    for finding in findings:
        rule_id = str(finding.get("rule_id", ""))
        severity = str(finding.get("severity", "low")).lower()
        if rule_id not in rule_index:
            rule_index[rule_id] = len(rules)
            rule: dict[str, Any] = {
                "id": rule_id,
                "name": rule_id,
                "shortDescription": {"text": str(finding.get("title", rule_id))},
                "fullDescription": {
                    "text": str(finding.get("description", finding.get("title", rule_id)))
                },
                "help": {"text": str(finding.get("remediation", ""))},
                "properties": {
                    "tags": [
                        "security",
                        *([str(finding["category"])] if finding.get("category") else []),
                    ],
                    "security-severity": _SECURITY_SEVERITY.get(severity, "5.5"),
                },
            }
            references = finding.get("references") or []
            if references:
                rule["helpUri"] = str(references[0])
            rules.append(rule)

        line = finding.get("line")
        results.append(
            {
                "ruleId": rule_id,
                "ruleIndex": rule_index[rule_id],
                "level": _LEVEL_BY_SEVERITY.get(severity, "warning"),
                "message": {
                    "text": str(finding.get("message") or finding.get("title") or rule_id)
                },
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": _uri(str(finding.get("file", "")))},
                            "region": {"startLine": int(line) if line else 1},
                        }
                    }
                ],
                "properties": {
                    "severity": severity,
                    "category": finding.get("category", ""),
                    "resource": finding.get("resource", ""),
                    "scoreImpact": finding.get("score_impact", 0),
                },
            }
        )

    metadata = report.get("metadata", {})
    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "deploy-guard",
                        "version": str(metadata.get("version", "0.1")),
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }


def write_sarif(report: dict[str, Any], output: Path | None) -> str:
    text = json.dumps(build_sarif(report), indent=2)
    if output:
        output.write_text(text, encoding="utf-8")
    return text
