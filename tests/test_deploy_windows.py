"""Windows deployment fault injection; the Docker executable is never invoked."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHELL = shutil.which("pwsh") or shutil.which("powershell")
pytestmark = pytest.mark.skipif(os.name != "nt" or not SHELL, reason="Windows PowerShell required")


def simulate(tmp_path, stage, relative=False, loaded=False):
    log = tmp_path / "docker.log"
    envfile = tmp_path / ".env"
    envfile.write_text("", encoding="utf-8")
    env = dict(os.environ, TEST_LOG=str(log), TEST_ENV_FILE=envfile.name if relative else str(envfile), FAIL_STAGE=stage,
               TEST_DEPLOY_SCRIPT=str(ROOT / "scripts/deploy-windows.ps1"), USE_LOADED="1" if loaded else "0")
    r = subprocess.run([SHELL, "-NoProfile", "-File", str(ROOT / "tests/windows_deploy_harness.ps1")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=tmp_path, timeout=30)
    return r, log.read_text(encoding="utf-8-sig") if log.exists() else ""


def test_windows_rename_failure_restarts_old_container(tmp_path):
    r, log = simulate(tmp_path, "rename")
    assert r.returncode != 0
    assert "start hw6-meals" in log, r.stderr
    assert "rm -f hw6-meals" not in log


@pytest.mark.parametrize("stage", ["run", "health"])
def test_windows_deployment_failure_rolls_back(tmp_path, stage):
    r, log = simulate(tmp_path, stage)
    assert r.returncode != 0
    assert "rename hw6-meals-previous hw6-meals" in log, r.stderr
    assert "start hw6-meals" in log


def test_windows_success_checks_version_before_removing_backup(tmp_path):
    r, log = simulate(tmp_path, "none")
    assert r.returncode == 0, r.stderr
    assert "EXPECTED_VERSION=2222222222222222222222222222222222222222" in log
    assert log.index("exec -e") < log.index("rm hw6-meals-previous")
    assert "Deployed and verified" in r.stdout


def test_windows_deploy_overrides_host_env_paths_and_ports(tmp_path):
    r, log = simulate(tmp_path, "none")
    assert r.returncode == 0, r.stderr
    run = next(line for line in log.splitlines() if line.startswith("run "))
    assert "-e DATA_DIR=/data" in run
    assert "-e HOST=0.0.0.0" in run
    assert "-e PORT=8000" in run


def test_windows_inspect_avoids_native_quoting_sensitive_templates(tmp_path):
    r, log = simulate(tmp_path, "none")
    assert r.returncode == 0, r.stderr
    assert "inspect --format" not in log
    assert "inspect hw6-meals" in log


def test_windows_supports_relative_env_file(tmp_path):
    r, log = simulate(tmp_path, "none", relative=True)
    assert r.returncode == 0, r.stderr
    assert "run -d" in log


def test_loaded_image_does_not_need_registry_pull(tmp_path):
    r, log=simulate(tmp_path,"none",loaded=True)
    assert r.returncode == 0, r.stderr
    assert not any(line.startswith("pull ") for line in log.splitlines())
    assert "inspect ghcr.io/" in log


def test_loaded_image_version_must_match_before_stopping_service(tmp_path):
    r, log=simulate(tmp_path,"bad-image",loaded=True)
    assert r.returncode != 0
    assert "stop " not in log
