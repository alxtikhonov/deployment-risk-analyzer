# Architecture

`deployment-risk-analyzer` ships the Python package `deploy_guard` and the CLI
`deploy-guard`. The tool is a single-process, local-first pipeline: it reads
infrastructure files from disk, runs deterministic rules, and writes JSON and
Markdown reports. There is no database, server, or cloud API dependency.

![Scan architecture](../assets/architecture.svg)

![Pull-request workflow](../assets/process.svg)

## Components

| Component | Responsibility |
|---|---|
| `deploy_guard/cli.py` | Click CLI entry point. Commands: `scan`, `explain`, `rules list`, `rules test`. Maps scan results and exceptions to exit codes. |
| `deploy_guard/service.py` | Orchestrates detection, loading, rule execution, scoring, report assembly, optional LLM enrichment, and `should_fail()`. |
| `deploy_guard/scanners/detector.py` | Detects project types from files and directories under the scan path. |
| `deploy_guard/scanners/k8s.py` | Loads Kubernetes YAML documents with PyYAML; falls back to a line-based parser. |
| `deploy_guard/scanners/helm.py` | Loads Helm template files that do not contain `{{ ... }}` template syntax. |
| `deploy_guard/scanners/terraform.py` | Loads `.tf` files with `python-hcl2`; keeps the raw text as a fallback. |
| `deploy_guard/rules/core_rules.py` | Defines the 20 built-in rules and registers them in `build_registry()`. |
| `deploy_guard/rules/engine.py` | `RuleRegistry` runs rules; `score_from_findings()` computes the score and category breakdown. |
| `deploy_guard/reporting/` | Builds the JSON payload and renders the Markdown report. |
| `deploy_guard/llm/providers.py` | `dummy`, `openai`, and `ollama` summary providers. |
| `deploy_guard/llm/redaction.py` | Regex redaction applied to the serialized report before an LLM call. |
| `deploy_guard/rules/extensions.py` | Entry-point discovery helper (`deploy_guard.rules`) — currently a skeleton and not wired into the registry. |

Package boundaries and the LLM safety decisions are recorded in
[ADR 0001](adr/0001-architecture-and-boundaries.md) and
[ADR 0002](adr/0002-llm-safety-and-opt-in-network.md).

## End-to-end scan flow

The order below mirrors `scan_path()` in `deploy_guard/service.py`.

1. **Detect project types.** `detect_project_types()` adds:
   - `helm` when `Chart.yaml` and a `templates/` directory exist at the scan root;
   - `terraform` when any `.tf` file exists outside `.terraform/`;
   - `k8s` when any `.yaml`/`.yml` file exists, excluding `templates/` files
     when a root `Chart.yaml` is present.
2. **Load inputs.** Each selected scanner produces documents (`docs`) or
   Terraform blocks (`tf_blocks`). Loaded file paths are stored in POSIX form so
   reports are identical across operating systems.
3. **Build `ScanContext`.** The context carries `path`, `types_detected`, `docs`,
   and `tf_blocks`.
4. **Run rules.** `RuleRegistry.run(ctx)` executes every registered rule and
   collects a flat list of `Finding` records (rule id, severity, category,
   impact, message, file, remediation, references).
5. **Score.** `score_from_findings()` sums `score_impact`, caps the score at 100,
   and accumulates uncapped category totals.
6. **Assemble the report.** `build_report()` adds `metadata.version = "0.1"` and
   a UTC timestamp. The summary contains the score, threshold, `pass`
   (`score < threshold`), and `duration_ms`. Findings and redaction metadata are
   included. When LLM is enabled, provider, summary text, and mitigations are
   stored under `llm`.
7. **Render Markdown.** `build_markdown()` renders the score, readiness,
   category breakdown, top 10 findings, mitigation checklist, and references.
8. **Optional LLM enrichment.** Unless `--no-llm` is passed, the serialized
   report is redacted with `redact_text()` and sent to the selected provider.
   The redaction replacement count, summary, and mitigations are stored in the
   report, then Markdown is rebuilt. The default provider is `dummy`, which
   performs no network I/O. `openai` and `ollama` make network calls.
9. **Emit output and exit code.** The CLI writes the requested format and exits
   with the gate result. Exceptions are printed to stderr and exit with code 2.

### Output behaviour

- With `--output`, every format writes its report to that path:
  `--format json` writes JSON, `--format md` writes Markdown, `--format sarif`
  writes SARIF 2.1.0 via `reporting/sarif_report.py`, and
  `--format both --output artifacts/report.json` writes both
  `artifacts/report.json` and `artifacts/report.md`.
- Parent directories are created automatically. Stdout then carries only short
  `Wrote <format> report to <path>` confirmations, not the report content.
- Without `--output`, `json`, `md` and `sarif` echo their report to stdout and
  `both` echoes Markdown.

## Scoring and the CI gate

Each finding has a fixed `score_impact` from its rule definition. The aggregate
score is:

```
score = min(100, sum(finding.score_impact))
```

Category totals in `breakdown` are not capped, so they can sum to more than the
aggregate score. For the demo fixture, the impacts total 188 and the aggregate
score is 100.

The CLI calls `should_fail(report, fail_on)`:

- It returns failure if `score >= threshold` (threshold defaults to 70).
- It also returns failure if any finding's severity is at or above `--fail-on`
  (default `high`; ordering is `low < medium < high < critical`).

Exit codes:

| Code | Meaning |
|---:|---|
| 0 | Gate passed: score below threshold and no finding at/above `--fail-on`. |
| 1 | Gate failed: score at/above threshold or a finding at/above `--fail-on`. |
| 2 | Runtime or configuration error, such as a missing path or invalid output location. |

### GitHub Actions

The checked-in workflow `.github/workflows/deploy-guard.yml` runs on
`pull_request`, installs the package, scans the repository, uploads
`report.json` and `report.md`, and appends the Markdown to the job summary. It
captures the scan exit code and fails the job only on exit code 2. The bundled
demo is intentionally insecure and exits 1, so failing on findings would make
every pull request to this repository red.

To gate a repository that contains real infrastructure, fail the check for
every non-zero exit code by changing the final step condition to:

```yaml
      - name: Enforce deployment risk gate
        if: steps.scan.outputs.exit_code != '0'
        run: |
          echo "deploy-guard gate failed (exit code ${{ steps.scan.outputs.exit_code }})." >&2
          exit 1
```

The local composite action `.github/actions/deploy-guard/action.yml` runs
`deploy-guard scan` directly, so a step that uses it fails on any non-zero exit
code. It assumes the repository was checked out first because its install step
runs `pip install -e .` from the workspace. It is not a standalone Marketplace
action for arbitrary external repositories.

A separate workflow, `.github/workflows/ci.yml`, runs Ruff, Mypy, and Pytest on
pushes to `main` and on pull requests.

## Built-in rules

There are 20 rules. Detection is static and intentionally explainable; most
Kubernetes checks inspect loaded YAML structures and most Terraform checks
inspect parsed blocks and their text representation.

| Rule | Severity | Impact | Category | Check |
|---|---|---:|---|---|
| K8S-SEC-001 | high | 10 | Kubernetes Security | Deployment/StatefulSet pod `runAsNonRoot` is not `true` |
| K8S-SEC-002 | critical | 15 | Kubernetes Security | A loaded document contains `'privileged': True` |
| K8S-SEC-003 | medium | 6 | Kubernetes Security | Workload `automountServiceAccountToken` is not `false` |
| K8S-SEC-004 | high | 8 | Kubernetes Security | Ingress has no `spec.tls` |
| K8S-REL-001 | high | 8 | Kubernetes Reliability | Workload has no `readinessProbe` |
| K8S-REL-002 | medium | 6 | Kubernetes Reliability | Workload has no `livenessProbe` |
| K8S-REL-003 | medium | 5 | Kubernetes Reliability | No `PodDisruptionBudget` document in the scan |
| K8S-REL-004 | medium | 4 | Kubernetes Reliability | Workload `replicas` is below 2 (missing means 1) |
| K8S-SCALE-001 | high | 8 | Kubernetes Scalability | Workload has no `resources` block |
| K8S-SCALE-002 | medium | 4 | Kubernetes Scalability | No `HorizontalPodAutoscaler` document in the scan |
| K8S-SCALE-003 | high | 8 | Supply Chain / CI Hygiene | Image uses `:latest` |
| K8S-SCALE-004 | medium | 5 | Supply Chain / CI Hygiene | Image reference is not pinned with `sha256:` |
| TF-SEC-001 | critical | 15 | Terraform Security | A Terraform block contains `public-read` |
| TF-SEC-002 | critical | 15 | Terraform Security | A Terraform block contains `0.0.0.0/0` |
| TF-SEC-003 | high | 10 | Terraform Security | IAM wildcard heuristic (`*` in the block or data text) |
| TF-BLAST-001 | high | 10 | Terraform Blast Radius | `aws_db_instance` without `deletion_protection` |
| TF-BLAST-002 | medium | 6 | Terraform Blast Radius | Module block without a `?ref=` pin |
| TF-BLAST-003 | medium | 5 | Supply Chain / CI Hygiene | `required_providers` has no version |
| SCH-001 | medium | 5 | Supply Chain / CI Hygiene | Image reference contains `:dev`, `:main`, or `:snapshot` |
| SCH-002 | medium | 7 | Supply Chain / CI Hygiene | A raw `Secret` manifest is present |

## Adding a rule

1. Add a `RuleMeta` and rule function to `deploy_guard/rules/core_rules.py`.
2. Register it in `build_registry()`.
3. Add tests and update the rule table above and the counts in the README if the
   total changes.

Rules receive the full `ScanContext`, so a rule can inspect both Kubernetes
documents and Terraform blocks. External rule loading through entry points is
only a skeleton today (`discover_external_rules()` is not called by the
registry), so new rules currently require a code change.
