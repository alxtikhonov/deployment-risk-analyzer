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


def test_host_namespace_workload_triggers_k8s_sec_005(tmp_path) -> None:
    (tmp_path / "deployment.yaml").write_text(
        """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: host-networked
spec:
  template:
    spec:
      hostNetwork: true
      hostPID: true
      containers:
        - name: app
          image: nginx@sha256:abc
""",
        encoding="utf-8",
    )
    report, _ = scan_path(str(tmp_path), llm_enabled=False)
    hits = [f for f in report["findings"] if f["rule_id"] == "K8S-SEC-005"]
    assert len(hits) == 1
    assert hits[0]["resource"] == "host-networked"
    assert hits[0]["severity"] == "high"
    assert "hostNetwork" in hits[0]["message"]
