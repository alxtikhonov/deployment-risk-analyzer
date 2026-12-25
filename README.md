# Deployment Risk Analyzer

![Deployment Risk Analyzer cover](assets/cover.png)

[![CI](https://github.com/alxtikhonov/deployment-risk-analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/alxtikhonov/deployment-risk-analyzer/actions/workflows/ci.yml)
[![deploy-guard workflow](https://github.com/alxtikhonov/deployment-risk-analyzer/actions/workflows/deploy-guard.yml/badge.svg)](https://github.com/alxtikhonov/deployment-risk-analyzer/actions/workflows/deploy-guard.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Deployment Risk Analyzer** (CLI: `deploy-guard`) statically reviews
Terraform, Kubernetes, and Helm changes and produces a risk score, a findings
list, and PR-ready JSON and Markdown reports. The built-in rules are
deterministic and local-first; an optional LLM summary can be layered on top
after redaction.

## Problem Statement

Infrastructure pull requests are reviewed under time pressure. A small Terraform
change can open SSH to `0.0.0.0/0` or make a bucket public; a Kubernetes manifest
can run privileged containers, use mutable `:latest` images, or omit probes and
resource limits. Reviewers need a consistent, fast, and explainable view of
those risks before merge, and CI needs a machine-readable result it can gate on.

Many analysis tools require cloud credentials or a live cluster, and some send
code to an external model by default. Teams need a tool that:

- works on files already present in a checkout, with no cloud access;
- applies the same checks across Terraform, Kubernetes manifests, and Helm charts;
- explains its score and findings instead of returning an opaque verdict;
- can be run locally by a developer and reused as a pull-request check; and
- keeps any external model interaction explicit, opt-in, and redacted.

## Solution

`deploy-guard` is a Python CLI and importable library that:

1. Detects Kubernetes, Helm, and Terraform inputs in a directory.
2. Loads YAML manifests and HCL blocks with safe local parsers and fallbacks.
3. Runs 21 deterministic rules covering Kubernetes security, reliability, and
   scalability, Terraform security and blast radius, and supply-chain hygiene.
4. Computes an aggregate risk score from `0` to `100`, with a per-category
   impact breakdown.
5. Emits a structured JSON report and a Markdown report suitable for a job
   summary or pull-request comment.
6. Optionally adds an LLM-written summary and mitigation checklist after
   redacting the serialized report.
7. Returns a CI-friendly exit code so a pipeline can pass or fail on the result.

It is deliberately read-only and static: it does not apply Terraform, render a
Helm release, or connect to a cluster. It complements, rather than replaces,
`terraform plan` review, admission control, and full policy engines.

## Live Demo / Sample Output

There is no hosted live demo. The repository includes an intentionally insecure
demo fixture and a report generated from the real CLI, so the output below can
be reproduced locally in a few seconds.

![Terminal rendering of the demo scan output](assets/screenshots/demo-scan.png)

```bash
python -m deploy_guard scan --path demo --format both --output examples/demo-report.json --no-llm
```

Abridged output from [`examples/demo-report.md`](examples/demo-report.md):

```markdown
# Deploy Guard Report
**Score:** 100/100
**Threshold:** 70
**Deployment Readiness:** ❌ FAIL

## Breakdown
| Category | Impact |
|---|---:|
| Kubernetes Security | 55 |
| Kubernetes Reliability | 46 |
| Kubernetes Scalability | 24 |
| Supply Chain / CI Hygiene | 33 |
| Terraform Security | 30 |

## Top Findings
- **K8S-SEC-001** (high): runAsNonRoot is not true — `demo/k8s/deployment.yaml`
- **K8S-SEC-002** (critical): container privileged=true — `demo/k8s/deployment.yaml`
- **K8S-SEC-003** (medium): automountServiceAccountToken not disabled — `demo/k8s/deployment.yaml`
- **K8S-SEC-004** (high): Ingress has no TLS — `demo/k8s/deployment.yaml`
```

The demo scan detects `["k8s", "terraform"]` and reports **25 findings**:
3 critical, 9 high, and 13 medium. Their impacts sum to 188, so the aggregate
score is capped at **100** against the default threshold of 70. The command
exits with code **1** by design: this is a failing gate, not a crash.

- Full Markdown report: [`examples/demo-report.md`](examples/demo-report.md)
- Full JSON report: [`examples/demo-report.json`](examples/demo-report.json)
- Walkthrough, schema, and other commands: [`docs/examples.md`](docs/examples.md)

## Architecture

![Scan architecture](assets/architecture.svg)

The pipeline lives in `deploy_guard/service.py`. Scanners load Kubernetes
documents, Helm templates that do not contain Go template expressions, and
Terraform blocks. The rule registry produces `Finding` records; the scoring
function sums their impacts (capped at 100); reporting builds the JSON payload
and renders Markdown from it. When LLM enrichment is enabled, the serialized
report is redacted and sent to the selected provider, then the summary and
mitigations are stored in the report and Markdown is rebuilt. LLM output never
changes the deterministic score or gate.

![Infrastructure change review workflow](assets/process.svg)

The checked-in pull-request workflow publishes the demo report and summary
without failing on findings, because the bundled demo is intentionally
insecure. Exit codes, the gate condition to use with real infrastructure, the
full rule table, and component responsibilities are documented in
[`docs/architecture.md`](docs/architecture.md) and the
[architecture decision records](docs/adr/0001-architecture-and-boundaries.md).

## Key Features

- **Mixed-project static scanning** with project-type detection for Kubernetes
  YAML, Helm chart templates at the scan root, and Terraform HCL.
- **21 deterministic built-in rules** across six categories, each with a
  severity, fixed score impact, remediation text, and reference links.
- **Explainable scoring** — `score = min(100, sum of finding impacts)` with an
  uncapped per-category breakdown and a configurable pass threshold.
- **PR-ready reports** — JSON for automation and Markdown for humans, including
  the top 10 findings, score, category breakdown, references, and (when LLM is
  enabled) a mitigation checklist.
- **CI gate** — fails when the score reaches the threshold or when a finding is
  at or above `--fail-on`; exits with code 2 on runtime or configuration errors.
- **Safe-by-default LLM path** — the default `dummy` provider makes no network
  calls; `openai` and `ollama` are used only when explicitly selected. The
  serialized report is pattern-redacted before any provider call, and
  `--no-llm` disables the LLM path entirely.
- **Local and offline** — scanning needs no cloud credentials, cluster, or
  network access, and sends no telemetry.
- **CI and container integration** — a GitHub Actions workflow, a local
  composite action, and a `Dockerfile`/Make targets.
- **Importable API** — `deploy_guard.service.scan_path(path, ...)` returns the
  report dictionary and Markdown string for use in other Python automation.
- **Cross-platform reports** — loaded file paths are normalized to forward
  slashes, and the CLI degrades gracefully when a Windows console cannot encode
  status characters.

The **21 built-in rules** are:

| Category | Rules |
|---|---|
| Kubernetes Security | `K8S-SEC-001` (runs as root), `K8S-SEC-002` (privileged), `K8S-SEC-003` (automount token), `K8S-SEC-004` (Ingress without TLS) |
| Kubernetes Reliability | `K8S-REL-001` (readiness probe), `K8S-REL-002` (liveness probe), `K8S-REL-003` (PodDisruptionBudget), `K8S-REL-004` (single replica) |
| Kubernetes Scalability | `K8S-SCALE-001` (CPU requests/limits), `K8S-SCALE-002` (HorizontalPodAutoscaler) |
| Terraform Security | `TF-SEC-001` (public S3 bucket), `TF-SEC-002` (open security group), `TF-SEC-003` (IAM wildcard) |
| Terraform Blast Radius | `TF-BLAST-001` (deletion protection), `TF-BLAST-002` (unpinned module), `TF-BLAST-003` (provider version) |
| Supply Chain / CI Hygiene | `K8S-SCALE-003` (`:latest`), `K8S-SCALE-004` (digest not pinned), `SCH-001` (mutable tag), `SCH-002` (raw Secret manifest), plus `TF-BLAST-003` |

Run `deploy-guard rules list` for the authoritative list. The exact checks and
their fixed impacts are in
[`docs/architecture.md`](docs/architecture.md#built-in-rules).

## Technology Stack

| Layer | Choices |
|---|---|
| Language | Python 3.12+ (uses `enum.StrEnum` and modern type syntax) |
| CLI | [Click](https://click.palletsprojects.com/) |
| Parsing | [PyYAML](https://pyyaml.org/) for manifests, [python-hcl2](https://github.com/amplify-education/python-hcl2) for Terraform files, with text fallbacks |
| Optional LLM | `openai` Python SDK for OpenAI, `requests` for a local Ollama server; no network libraries are used by the default path |
| Reporting | Standard-library JSON and Markdown builders, UTC timestamps |
| Quality | Pytest, Ruff, Mypy |
| Automation | GitHub Actions workflows, local composite action, Makefile, Dockerfile |
| Documentation | Markdown, SVG architecture/process diagrams, rendered terminal screenshot |
| Runtime shape | Single-process CLI/library; no web server, database, or queue |

## Quick Start

Requirements: Python 3.12 or newer, Git, and (optionally) Docker or GNU Make.

Install from PyPI (the distribution is `oskerine-deploy-guard`; the CLI command stays `deploy-guard`):

```bash
pip install oskerine-deploy-guard
# or run without installing
uvx --from oskerine-deploy-guard deploy-guard --help
```

From a source checkout:

```bash
git clone https://github.com/alxtikhonov/deployment-risk-analyzer.git
cd deployment-risk-analyzer
python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

python -m pip install -e ".[dev]"
python -m deploy_guard scan --path demo --format md --no-llm
```

The last command prints the report and exits with code 1 because the demo has
findings. To create both report files:

```bash
python -m deploy_guard scan --path demo --format both --output examples/demo-report.json --no-llm
```

Write to a separate artifacts directory in CI:

```bash
deploy-guard scan --path . --format both --output artifacts/report.json --no-llm
```

With `--format both`, the JSON goes to `artifacts/report.json` and the Markdown
to `artifacts/report.md`. When `--output` is given, reports are written to files
and stdout contains only a short `Wrote ... report to ...` confirmation;
without `--output`, `json`, `md` and `sarif` echo their report and `both`
echoes Markdown. `--format md --output report.md` writes Markdown to that path,
and parent directories are created automatically. `--format sarif` emits a
SARIF 2.1.0 document for code-scanning ingestion (one rule per rule ID,
`error`/`warning`/`note` levels from the finding severity, `security-severity`
in rule properties) and follows the same `--output` rules.

`--baseline <report.json>` takes a previous JSON report and suppresses the findings
that match it on rule, file, resource and message. The score, category breakdown and
gate are recomputed from the remaining findings, and the report records
`baseline.suppressed`; use it to adopt the scanner on an existing repository without
failing the gate on the first run.

### Make targets

```bash
make install        # python3.12 -m pip install -e .[dev]
make test           # ruff, mypy, pytest
make demo           # prints the demo report; tolerates the expected gate exit 1
make docker-build   # docker build -t deploy-guard:local .
make docker-run-demo
```

The Makefile defaults to `PYTHON=python3.12`; override it if your interpreter
has a different name, for example `make PYTHON=python test`.

### CLI commands

```text
deploy-guard scan --path <dir> [--format json|md|sarif|both] [--output <file>]
                  [--baseline <report.json>]
                  [--risk-threshold 70] [--no-llm]
                  [--llm-provider openai|ollama|dummy]
                  [--fail-on low|medium|high]
deploy-guard explain --report <report.json>
deploy-guard rules list
deploy-guard rules test --path <dir>
```

`--risk-threshold` defaults to 70, `--fail-on` defaults to `high`, and the
provider defaults to `dummy`; `--baseline` is optional. A scan fails when
`score >= threshold` **or** any finding's severity is at or above `--fail-on`.

### Optional LLM summary

Without `--no-llm`, the CLI uses the selected provider. The default provider is
`dummy`, which is local and returns canned summary text and mitigations. To opt
into a real model:

```bash
# OpenAI (requires the optional llm extra and OPENAI_API_KEY)
python -m pip install -e ".[llm]"
export OPENAI_API_KEY=...
deploy-guard scan --path demo --llm-provider openai

# Ollama (local server; OLLAMA_HOST and OLLAMA_MODEL are optional)
export OLLAMA_HOST=http://localhost:11434
export OLLAMA_MODEL=llama3.1
deploy-guard scan --path demo --llm-provider ollama

# Deterministic report only
deploy-guard scan --path demo --no-llm
```

Before a provider call, `redact_text()` removes these pattern classes from the
serialized report:

- values following keys matching `password`, `secret`, `token`, `apikey`,
  `api_key`, `private_key`, `client_secret`, or `access_key` with `:` or `=`;
- AWS access key IDs (`AKIA...`);
- `Bearer` tokens; and
- PEM private-key blocks.

Redaction is best-effort regex matching, not a guarantee (see Known
Limitations). Redaction metadata (`enabled`, `replacements_count`) is stored in
the JSON report.

### Docker

```bash
docker build -t deploy-guard:local .
docker run --rm -v "$PWD:/app" deploy-guard:local scan --path /app/demo --format md --no-llm
```

The container entrypoint is `deploy-guard`. The demo scan exits 1 because of
its findings, which is expected. On Windows PowerShell, `${PWD}:/app` is the
usual path substitution for the bind mount.

### GitHub Actions

- `.github/workflows/ci.yml` runs Ruff, Mypy, and Pytest on pushes to `main` and
  on pull requests.
- `.github/workflows/deploy-guard.yml` runs on `pull_request`, scans the
  checkout, uploads `artifacts/report.json` and `artifacts/report.md`, appends
  the Markdown to the job summary, and fails only when the scan itself errors
  (exit code 2). It is report-only for this repository because the bundled demo
  intentionally exits 1. See
  [`docs/architecture.md`](docs/architecture.md#github-actions) for the
  one-line condition that makes findings fail a check in your own repository.
- `.github/actions/deploy-guard/action.yml` is a local composite action for a
  scan after checkout in this repository. It runs `pip install -e .` and
  `deploy-guard scan`, so a step that uses it fails on any non-zero exit code.

## Performance Benchmarks

Only one real, local measurement is available. It was produced by
[`scripts/benchmark_scan.py`](scripts/benchmark_scan.py) on the demo fixture
(4 files, 25 findings) with LLM disabled, 30 measured iterations plus 3 warm-up
runs. Environment: Python 3.12.10, Windows 11 (AMD64), 12 logical CPUs.

| Mode | Min | Median | Mean | p95 | Max |
|---|---:|---:|---:|---:|---:|
| In-process API scan | 15.99 ms | 26.75 ms | 28.26 ms | 45.57 ms | 54.31 ms |
| CLI subprocess, end to end | 717.56 ms | 1239.65 ms | 1326.11 ms | 3042.00 ms | 3138.50 ms |

The CLI subprocess time includes interpreter startup, imports, scanning, and
JSON serialization and was noticeably noisy. The fixture is tiny; there are no
benchmarks for large repositories, memory use, templated Helm rendering,
Terraform plan data, or LLM-provider latency. No other performance numbers are
claimed. Reproduce the run and read the caveats in
[`docs/benchmarks.md`](docs/benchmarks.md).

## Testing

```bash
python -m ruff check .
python -m mypy deploy_guard
python -m pytest -q
```

At the time of writing, Ruff reports no issues, Mypy reports no issues in
`deploy_guard`, and the test suite has 8 passing tests:

- `tests/test_detector.py` — project-type detection for the mixed demo;
- `tests/test_scoring.py` — score range/breakdown and POSIX report paths;
- `tests/test_markdown.py` — Markdown section rendering;
- `tests/test_redaction.py` — secret redaction;
- `tests/test_cli.py` — CLI JSON output and gate exit code, rule count/output,
  and the console-encoding fallback.

The same commands run in `.github/workflows/ci.yml`. Tests use local fixtures
only; there are no live cluster, cloud, Helm render, or Terraform-plan
integration tests.

## Design Decisions & Trade-offs

- **Deterministic first, LLM optional.** Rules and scoring never depend on a
  model, so builds are reproducible and the checker works offline. The LLM adds
  narrative and a checklist only. The trade-off is that summaries do not
  discover new risks; the default `dummy` provider returns canned text unless a
  real provider is selected.
- **Static and credential-free.** Reading files avoids cloud permissions, state
  handling, and cluster access, and is safe to run in a PR check. It also means
  the tool has no diff awareness, no Terraform plan evaluation, and no rendered
  Helm values.
- **Explainable additive scoring.** A fixed impact per finding is easy to audit
  and explain, but the score saturates at 100 (the demo's impacts total 188) and
  category totals are uncapped. Threshold and severity gates are separate so
  teams can require either a low score or no high-severity findings.
- **Parsed structures plus targeted string heuristics.** YAML and HCL are parsed
  where possible, with fallback parsers for malformed or partially supported
  input. This keeps dependencies light but produces document-level checks and
  occasional false positives; see the rule table for exact conditions.
- **Local-first defaults.** The default provider performs no network I/O, and
  redaction uses explicit patterns. `--no-llm` removes even the dummy narrative.
  Regex redaction can miss secrets or over-redact, so don't treat it as a
  guarantee when sending code to a third-party provider.
- **Report-oriented CI integration.** JSON is the source payload and Markdown is
  rendered from it; path separators are normalized for cross-platform reports.
  The checked-in workflow is report-only for the intentionally failing demo,
  while the CLI and local composite action expose the actual gate.
- **Single-process architecture.** The project stays a CLI/library without a
  server, database, or plugin runtime. The entry-point discovery helper is not
  wired yet, so adding rules requires a code change.
- Architecture boundaries and LLM safety are recorded in
  [ADR 0001](docs/adr/0001-architecture-and-boundaries.md) and
  [ADR 0002](docs/adr/0002-llm-safety-and-opt-in-network.md).

## Known Limitations

- **Nested Helm charts are not detected as Helm.** Detection requires
  `Chart.yaml` and `templates/` at the scan root. During the combined `demo`
  scan, `demo/helm` is therefore loaded by the Kubernetes scanner; scanning
  `demo/helm` directly detects `helm`. This is visible in the sample report's
  `types_detected: ["k8s", "terraform"]`.
- **Helm support is partial.** Templates containing `{{ ... }}` are skipped, no
  `helm template` rendering or values merging is performed, and chart
  dependencies are not analyzed.
- **Terraform analysis is static HCL.** There is no `terraform plan` diff, state
  awareness, module resolution, or cloud API evaluation. Most checks are
  heuristic and can produce false positives or miss equivalent constructs.
- **Kubernetes checks are coarse.** Only a small set of kinds and patterns is
  inspected. Some checks are document-level (for example, a probe present
  anywhere in a workload document can satisfy the check), PDB/HPA checks look
  at the whole scan rather than matching each workload, and there is no schema
  validation. `line` is always `null` in findings.
- **Scoring saturates.** The aggregate score is capped at 100 while category
  totals are not; a report can show a breakdown sum above 100. Findings are not
  deduplicated or weighted beyond their fixed impacts.
- **Redaction is pattern-based.** New secret formats or unusual syntax can slip
  through, and harmless values can be replaced. External provider calls send the
  redacted serialized report and depend on network availability, credentials,
  and that provider's data policies. Ollama is local but still contacted over
  HTTP.
- **Workflow scope.** The checked-in `deploy-guard` workflow publishes reports
  but does not fail on findings (only on scan errors) because the demo is
  insecure. It scans the whole repository checkout, not just changed files, and
  it does not post inline PR comments; a SARIF report is available from
  `--format sarif` for manual code-scanning upload.
- **CLI/output quirks.** When a legacy console cannot encode a character, the
  CLI replaces it (for example, the ❌ marker may print as `?`); report files
  remain UTF-8. `--output` now works for every report format and creates parent
  directories automatically.
- **Extension and automation gaps.** External rule entry points are discovered
  by a helper but not loaded into the registry; there is no published reusable
  action or hosted demo; and the composite action assumes a local repository
  checkout.
- **Benchmark coverage is thin.** The only measured benchmark is the four-file
  demo on one Windows machine; no large-repository, memory, or model-latency
  measurements exist.
- **Test coverage is fixture-level.** There are no live cloud, cluster, Helm
  render, or Terraform-plan integration tests.

## Roadmap

- Add Terraform plan JSON diff analysis and PR-diff-scoped scanning.
- Render Helm charts with `helm template`/values merging and discover nested
  charts.
- Add OPA/Rego policy-pack support and inline pull-request comments with
  GitHub Checks integration.
- Expand rules for additional Kubernetes kinds, cloud providers, and supply-chain
  checks; add per-resource inline suppression.
- Wire external rule loading through the existing entry-point helper and
  document a stable rule API.
- Strengthen redaction with entropy checks and allowlists, and add provider
  timeouts/caching.
- Add reproducible large-fixture benchmarks and running them in CI.
- Add an optional hosted demo or public sample report page.

## License

MIT License. See [`LICENSE`](LICENSE).
