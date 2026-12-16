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
