from deploy_guard.service import scan_path


def test_scoring_has_range() -> None:
    report, _ = scan_path("demo", llm_enabled=False)
    assert 0 <= report["summary"]["score"] <= 100
    assert isinstance(report["breakdown"], dict)


def test_demo_findings_use_posix_paths() -> None:
    report, _ = scan_path("demo", llm_enabled=False)
    files = {finding["file"] for finding in report["findings"]}
    assert "demo/k8s/deployment.yaml" in files
    assert all("\\" not in path for path in files)
