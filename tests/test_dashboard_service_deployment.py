"""Deployment must preserve the live service until its candidate passes."""
from pathlib import Path
import shutil
import subprocess

import pytest

from scripts import dashboard_service as deploy


@pytest.mark.parametrize("public", [False, True])
def test_access_profile_is_explicit_and_keeps_protected_default(public):
    profile = deploy.access_profile(public)
    if public:
        assert "LoadCredential=\n" in profile
        assert 'DASHBOARD_SECURITY_ENABLED=0' in profile
        assert 'DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC=1' in profile
        assert 'DASHBOARD_BIND_HOST=0.0.0.0' in profile
    else:
        assert 'DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC=0' in profile
        assert 'LoadCredential=' not in profile
        assert 'DASHBOARD_SECURITY_ENABLED=0' not in profile


@pytest.mark.parametrize("value", [
    "http://example.com", "https://user:secret@example.com", "https://example.com/path",
    "https://example.com?token=secret", "https://example.com#secret", "file:///etc/passwd",
])
def test_ingress_rejects_unsafe_origins(value):
    with pytest.raises(deploy.DeploymentError):
        deploy.ingress_url(value)


def test_protected_verifier_rejects_anonymous_metrics_even_with_good_token(monkeypatch):
    monkeypatch.setattr(deploy, "http_json", lambda *args: (200, {"ok": True}))
    with pytest.raises(deploy.DeploymentError, match="without authentication"):
        deploy.verify("http://127.0.0.1:5001", "test-token")


def test_public_verifier_does_not_require_or_transmit_a_credential(monkeypatch):
    calls = []
    def request(*args):
        calls.append(args)
        return 200, {"ok": True}
    monkeypatch.setattr(deploy, "http_json", request)
    deploy.verify("http://127.0.0.1:5001", None, require_auth=False)
    assert calls == [("http://127.0.0.1:5001", "/healthz"),
                     ("http://127.0.0.1:5001", deploy.METRICS, None)]


def test_public_main_never_loads_or_generates_token(tmp_path, monkeypatch):
    monkeypatch.setattr(deploy, "CONFIG", tmp_path / "missing.json")
    monkeypatch.setattr(deploy, "credential", lambda path: pytest.fail("must not read a token"))
    calls = []
    monkeypatch.setattr(deploy, "install", lambda *args: calls.append(args))
    assert deploy.main(["install", "--public-unauthenticated"]) == 0
    assert calls == [(None, None, False, True)]


def test_saved_public_profile_is_reused_by_maintenance(tmp_path, monkeypatch):
    config = tmp_path / "deployment.json"
    config.write_text('{"public_unauthenticated": true}')
    monkeypatch.setattr(deploy, "CONFIG", config)
    monkeypatch.setattr(deploy, "credential", lambda path: pytest.fail("must not read a token"))
    calls = []
    monkeypatch.setattr(deploy, "install", lambda *args: calls.append(args))
    assert deploy.main(["install"]) == 0
    assert calls == [(None, None, False, True)]


def test_protected_choice_overrides_saved_public_profile(tmp_path, monkeypatch):
    config = tmp_path / "deployment.json"
    config.write_text('{"public_unauthenticated": true}')
    monkeypatch.setattr(deploy, "CONFIG", config)
    monkeypatch.setattr(deploy, "credential", lambda path: "retained-token")
    calls = []
    monkeypatch.setattr(deploy, "install", lambda *args: calls.append(args))
    assert deploy.main(["install", "--protected", "--ssh-tunnel-only"]) == 0
    assert calls == [("retained-token", None, True, False)]


def test_recovery_workflows_use_the_verified_installer():
    root = Path(__file__).resolve().parents[1]
    for name in ("hetzner-restore-dashboard.yml", "hetzner-repair-autodeploy.yml"):
        workflow = (root / ".github/workflows" / name).read_text(encoding="utf-8")
        assert "python3 scripts/dashboard_service.py install" in workflow
        assert "python3 scripts/dashboard_service.py verify" in workflow
        assert "cp systemd/cryptomaster-dashboard.service" not in workflow
        assert "curl -fsS -m 4" not in workflow


@pytest.mark.parametrize("name", ["hetzner-restore-dashboard.yml", "hetzner-repair-autodeploy.yml"])
def test_recovery_workflow_yaml_and_embedded_shell_syntax(name, tmp_path):
    import yaml
    root = Path(__file__).resolve().parents[1]
    document = yaml.safe_load((root / ".github/workflows" / name).read_text(encoding="utf-8"))
    bash = shutil.which("bash")
    if not bash and Path("C:/Program Files/Git/bin/bash.exe").is_file():
        bash = "C:/Program Files/Git/bin/bash.exe"
    if not bash:
        pytest.skip("bash syntax checker unavailable")
    for job in document["jobs"].values():
        for index, step in enumerate(job["steps"]):
            if "run" in step:
                script = tmp_path / f"step-{index}.sh"
                script.write_text(step["run"], encoding="utf-8", newline="\n")
                result = subprocess.run([bash, "-n", str(script)], text=True, capture_output=True, timeout=20)
                assert result.returncode == 0, result.stderr


@pytest.fixture
def install_host(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    app = tmp_path / "app"
    (app / "systemd").mkdir(parents=True)
    (app / "systemd" / deploy.UNIT).write_text(
        (root / "systemd" / deploy.UNIT).read_text(encoding="utf-8"), encoding="utf-8")
    unit_dir = tmp_path / "units"
    unit_dir.mkdir()
    destination = unit_dir / deploy.UNIT
    destination.write_text("PREVIOUS UNIT")
    profile = unit_dir / "service.d/profile.conf"
    profile.parent.mkdir()
    profile.write_text("PREVIOUS PROFILE")
    monkeypatch.setattr(deploy, "APP", app)
    monkeypatch.setattr(deploy, "UNIT_DIR", unit_dir)
    monkeypatch.setattr(deploy, "PROFILE", profile)
    monkeypatch.setattr(deploy, "CANDIDATE_FILE", tmp_path / "candidate.service")
    monkeypatch.setattr(deploy, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(deploy, "ensure_host", lambda: None)
    monkeypatch.setattr(deploy, "provision_reads", lambda: None)
    monkeypatch.setattr(deploy, "check_reads", lambda: None)
    calls = []
    def run(*args):
        calls.append(args)
        return ""
    monkeypatch.setattr(deploy, "run", run)
    monkeypatch.setattr(deploy.subprocess, "run", lambda *args, **kwargs: None)
    return destination, profile, calls


def test_failed_candidate_preserves_both_live_unit_and_profile(install_host, monkeypatch):
    destination, profile, calls = install_host
    def failed(*args):
        raise deploy.DeploymentError("candidate failed")
    monkeypatch.setattr(deploy, "wait_verified", failed)
    with pytest.raises(deploy.DeploymentError, match="candidate failed"):
        deploy.install(None, None, False, True)
    assert destination.read_text() == "PREVIOUS UNIT"
    assert profile.read_text() == "PREVIOUS PROFILE"
    assert ("systemctl", "restart", deploy.UNIT) not in calls
    assert not deploy.CANDIDATE_FILE.exists()


def test_failed_production_check_restores_both_unit_and_profile(install_host, monkeypatch):
    destination, profile, calls = install_host
    def verify(base, token, service, require_auth):
        assert token is None and not require_auth
        if service == deploy.UNIT:
            assert "User=cryptomaster-dashboard" in destination.read_text()
            assert "DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC=1" in profile.read_text()
            raise deploy.DeploymentError("production failed")
    monkeypatch.setattr(deploy, "wait_verified", verify)
    with pytest.raises(deploy.DeploymentError, match="production failed"):
        deploy.install(None, None, False, True)
    assert destination.read_text() == "PREVIOUS UNIT"
    assert profile.read_text() == "PREVIOUS PROFILE"
    assert calls.count(("systemctl", "restart", deploy.UNIT)) == 2
    assert not deploy.CONFIG.exists()


def test_success_records_public_profile_only_after_candidate_and_live_checks(install_host, monkeypatch):
    destination, profile, calls = install_host
    checks = []
    monkeypatch.setattr(deploy, "wait_verified", lambda *args: checks.append(args))
    deploy.install(None, None, False, True)
    assert [args[2] for args in checks] == [deploy.CANDIDATE, deploy.UNIT]
    assert "User=cryptomaster-dashboard" in destination.read_text()
    assert "DASHBOARD_BIND_HOST=0.0.0.0" in profile.read_text()
    assert deploy.CONFIG.is_file()
    assert not deploy.CANDIDATE_FILE.exists()
