# Examples

The repository includes a deliberately insecure demo fixture and a report
generated from it by the real CLI. The checked-in files are:

| File | Description |
|---|---|
| [`demo/k8s/deployment.yaml`](../demo/k8s/deployment.yaml) | Deployment with `privileged: true`, `nginx:latest`, one replica, missing probes/resources, an Ingress without TLS, and a raw Secret. |
| [`demo/helm/templates/deployment.yaml`](../demo/helm/templates/deployment.yaml) | Helm template with the same kind of insecure Deployment; no Go template expressions. |
| [`demo/tf/main.tf`](../demo/tf/main.tf) | Public S3 bucket and a security group opening SSH to `0.0.0.0/0`. |
| [`examples/demo-report.md`](../examples/demo-report.md) | Markdown report written by `deploy-guard scan`. |
| [`examples/demo-report.json`](../examples/demo-report.json) | JSON report written by the same command. |

![Terminal rendering of the demo scan output](../assets/screenshots/demo-scan.png)

The image is a terminal-style rendering of the actual Markdown output (an
excerpt of the top findings). The full report is in
[`examples/demo-report.md`](../examples/demo-report.md).

## Reproduce the sample

Run from the repository root after installing the project:

```bash
python -m deploy_guard scan --path demo --format both --output examples/demo-report.json --no-llm
```

The command writes `examples/demo-report.json` and `examples/demo-report.md`,
prints the Markdown report, and exits with code 1 because the fixture triggers
findings. That non-zero exit is the expected gate result, not a crash. The
`examples/` directory must exist before running the command.

To view the report without treating the exit code as an error in a shell
pipeline, use the usual shell techniques, for example:

```bash
python -m deploy_guard scan --path demo --format md --no-llm || true
```

In PowerShell, check `$LASTEXITCODE` after the command.

## What the demo report contains

- **Metadata:** scanned path `demo`, detected types `["k8s", "terraform"]`,
  report schema version `0.1`, UTC timestamp.
- **Summary:** score `100`, threshold `70`, `pass: false`. The `duration_ms`
  value varies between runs.
- **Breakdown:** Kubernetes Security 55, Kubernetes Reliability 46, Kubernetes
  Scalability 24, Supply Chain / CI Hygiene 33, Terraform Security 30. These
  category totals add up to 188 because they are uncapped; the aggregate score
  is capped at 100.
- **Findings:** 25 total — 3 critical, 9 high, 13 medium, 0 low. The Kubernetes
  manifest contributes 13, the Helm template contributes 10 (loaded as
  Kubernetes YAML; see the known limitation below), and the Terraform file
  contributes 2.
- **LLM fields:** with `--no-llm`, `llm.enabled` and `redaction.enabled` are
  `false`, `summary_text` is empty, and the mitigation checklist is empty.

The first two metadata and summary blocks in the JSON look like this (the
timestamp and duration are from the checked-in run):

```json
{
  "metadata": {
    "scanned_paths": ["demo"],
    "types_detected": ["k8s", "terraform"],
    "version": "0.1",
    "timestamp": "2026-12-16T08:40:22.312574+00:00"
  },
  "summary": {
    "score": 100,
    "threshold": 70,
    "pass": false,
    "duration_ms": 388
  }
}
```

Each finding carries `rule_id`, `title`, `severity`, `category`,
`score_impact`, `description`, `remediation`, `references`, `file`, `line`
(currently `null`), `resource`, and `message`. For example:

```json
{
  "rule_id": "K8S-SEC-002",
  "title": "Privileged container",
  "severity": "critical",
  "category": "Kubernetes Security",
  "score_impact": 15,
  "description": "privileged true",
  "remediation": "Disable privileged mode",
  "references": [
    "https://kubernetes.io/docs/tasks/configure-pod-container/security-context/"
  ],
  "file": "demo/k8s/deployment.yaml",
  "line": null,
  "resource": "insecure-app",
  "message": "container privileged=true"
}
```

## Other commands to try

```bash
# Human-readable list of the 20 built-in rules
python -m deploy_guard rules list

# JSON-only output (instead of echoing, --output writes the report to a file)
python -m deploy_guard scan --path demo --format json --no-llm

# Re-render Markdown from a saved JSON report
python -m deploy_guard explain --report examples/demo-report.json

# Rule findings and score only
python -m deploy_guard rules test --path demo

# Deterministic summary and mitigation checklist from the built-in dummy provider
python -m deploy_guard scan --path demo --format md --llm-provider dummy

# Lower the threshold and raise the gate's severity requirement; the score gate
# still fails while score >= threshold
python -m deploy_guard scan --path demo --risk-threshold 80 --fail-on critical --no-llm
```

### Helm chart as its own scan root

The detector recognises a Helm chart when `Chart.yaml` and `templates/` are at
the scan root. Running the following scans the demo chart with the Helm scanner
rather than as a generic YAML directory:

```bash
python -m deploy_guard scan --path demo/helm --format md --no-llm
```

In this fixture the detected types are `helm` and `k8s` (`values.yaml` also
triggers Kubernetes-style YAML detection), and templates without Go template
expressions are loaded, yielding 10 findings from the chart template. The
values file is not merged into the template; see
[Known Limitations](../README.md#known-limitations).

## Limitations visible in this example

- The combined `demo` scan reports `types_detected: ["k8s", "terraform"]`
  because `demo/helm/Chart.yaml` is nested one level below the scan root. The
  Helm template is still loaded by the Kubernetes scanner, which is why its 10
  findings appear under Kubernetes categories.
- The sample was generated on Windows; paths are normalised to forward slashes
  by the scanners, so the reports match the format produced on Linux.
- Without an LLM provider, the Markdown mitigation checklist is empty. The
  deterministic rules still provide a `remediation` field for every finding in
  the JSON report.
