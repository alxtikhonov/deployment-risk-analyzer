import json

import click
from click.testing import CliRunner
from pytest import MonkeyPatch

import deploy_guard.cli as cli


def test_scan_cli_emits_json_and_fails_gate() -> None:
    result = CliRunner().invoke(cli.main, ["scan", "--path", "demo", "--format", "json", "--no-llm"])
    assert result.exit_code == 1
    report = json.loads(result.output)
    assert report["summary"]["score"] == 100
    assert report["summary"]["pass"] is False
    assert report["metadata"]["types_detected"] == ["k8s", "terraform"]
    assert report["findings"]


def test_rules_list_has_builtin_rules() -> None:
    result = CliRunner().invoke(cli.main, ["rules", "list"])
    assert result.exit_code == 0
    lines = [line for line in result.output.splitlines() if line.strip()]
    assert len(lines) == 20
    assert lines[0].startswith("K8S-SEC-001\thigh\t")


def test_echo_falls_back_when_console_encoding_fails(monkeypatch: MonkeyPatch) -> None:
    seen: list[str] = []
    real_echo = click.echo

    def fake_echo(message: str, *, err: bool = False) -> None:
        seen.append(message)
        if len(seen) == 1:
            raise UnicodeEncodeError("charmap", message, 0, 1, "cannot encode character")
        real_echo(message, err=err)

    monkeypatch.setattr(cli.click, "echo", fake_echo)
    cli._echo("Deployment Readiness: \u274c FAIL")
    assert len(seen) == 2
    assert "Deployment Readiness:" in seen[-1]


def test_md_format_with_output_writes_markdown_file(tmp_path) -> None:
    out = tmp_path / "nested" / "report.md"
    result = CliRunner().invoke(
        cli.main,
        ["scan", "--path", "demo", "--format", "md", "--output", str(out), "--no-llm"],
    )
    assert result.exit_code == 1
    assert "Deployment Readiness" in out.read_text(encoding="utf-8")
    assert "Deployment Readiness" not in result.output
    assert f"Wrote Markdown report to {out}" in result.output


def test_json_with_output_does_not_echo_report(tmp_path) -> None:
    out = tmp_path / "nested" / "report.json"
    result = CliRunner().invoke(
        cli.main,
        ["scan", "--path", "demo", "--format", "json", "--output", str(out), "--no-llm"],
    )
    assert result.exit_code == 1
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["summary"]["score"] == 100
    assert '"findings"' not in result.output
    assert f"Wrote JSON report to {out}" in result.output


def test_both_with_output_writes_json_and_markdown_files(tmp_path) -> None:
    out = tmp_path / "nested" / "report.json"
    result = CliRunner().invoke(
        cli.main,
        ["scan", "--path", "demo", "--format", "both", "--output", str(out), "--no-llm"],
    )
    assert result.exit_code == 1
    assert json.loads(out.read_text(encoding="utf-8"))["summary"]["score"] == 100
    md = out.with_suffix(".md")
    assert "Deployment Readiness" in md.read_text(encoding="utf-8")
    assert "Deployment Readiness" not in result.output
    assert f"Wrote JSON report to {out}" in result.output
    assert f"Wrote Markdown report to {md}" in result.output
