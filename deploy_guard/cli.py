from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from deploy_guard.reporting.json_report import write_json
from deploy_guard.reporting.markdown_report import build_markdown
from deploy_guard.reporting.sarif_report import write_sarif
from deploy_guard.rules.core_rules import build_registry
from deploy_guard.service import apply_baseline, load_baseline, scan_path, should_fail


def _echo(message: str, *, err: bool = False) -> None:
    """Write to the console, degrading characters the output encoding cannot represent."""
    try:
        click.echo(message, err=err)
    except UnicodeEncodeError:
        stream = sys.stderr if err else sys.stdout
        encoding = getattr(stream, "encoding", None) or "utf-8"
        safe = message.encode(encoding, errors="replace").decode(encoding)
        click.echo(safe, err=err)


@click.group()
def main() -> None:
    """deploy-guard CLI."""


@main.command()
@click.option("--path", "path_", required=True, type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["json", "md", "sarif", "both"]), default="both")
@click.option("--output", type=click.Path(dir_okay=False), default="")
@click.option("--baseline", "baseline", type=click.Path(exists=True, dir_okay=False), default=None)
@click.option("--risk-threshold", default=70, type=int)
@click.option("--no-llm", is_flag=True, default=False)
@click.option("--llm-provider", type=click.Choice(["openai", "ollama", "dummy"]), default="dummy")
@click.option("--fail-on", type=click.Choice(["low", "medium", "high"]), default="high")
def scan(path_: str, fmt: str, output: str, baseline: str | None, risk_threshold: int, no_llm: bool, llm_provider: str, fail_on: str) -> None:
    try:
        report, md = scan_path(path_, threshold=risk_threshold, llm_enabled=not no_llm, llm_provider=llm_provider)
        if baseline:
            apply_baseline(report, load_baseline(baseline))
            report["baseline"]["file"] = baseline
            md = build_markdown(report)
        out = Path(output) if output else None
        if out is not None:
            out.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "json":
            text = write_json(report, out)
            if out is None:
                _echo(text)
            else:
                _echo(f"Wrote JSON report to {out}")
        elif fmt == "sarif":
            text = write_sarif(report, out)
            if out is None:
                _echo(text)
            else:
                _echo(f"Wrote SARIF report to {out}")
        elif fmt == "both":
            if out is None:
                _echo(md)
            else:
                md_path = out.with_suffix(".md")
                write_json(report, out)
                md_path.write_text(md, encoding="utf-8")
                _echo(f"Wrote JSON report to {out}")
                _echo(f"Wrote Markdown report to {md_path}")
        elif fmt == "md":
            if out is None:
                _echo(md)
            else:
                out.write_text(md, encoding="utf-8")
                _echo(f"Wrote Markdown report to {out}")
        sys.exit(1 if should_fail(report, fail_on) else 0)
    except Exception as exc:
        _echo(f"deploy-guard error: {exc}", err=True)
        sys.exit(2)


@main.command()
@click.option("--report", "report_path", required=True, type=click.Path(exists=True, dir_okay=False))
def explain(report_path: str) -> None:
    data = json.loads(Path(report_path).read_text(encoding="utf-8"))
    _echo(build_markdown(data))


@main.group()
def rules() -> None:
    """Manage rules."""


@rules.command("list")
def list_rules() -> None:
    reg = build_registry()
    for r in reg.list_rules():
        _echo(f"{r.id}\t{r.severity.value}\t{r.category}\t{r.title}")


@rules.command("test")
@click.option("--path", "path_", required=True, type=click.Path(exists=True, file_okay=False))
def test_rules(path_: str) -> None:
    report, _ = scan_path(path_, llm_enabled=False)
    _echo(json.dumps({"findings": report["findings"], "score": report["summary"]["score"]}, indent=2))
