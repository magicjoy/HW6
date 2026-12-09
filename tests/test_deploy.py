"""Exercise the real deploy script with a fake Docker CLI; never touch containers."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "deploy.sh"
BASH = str(Path("C:/Program Files/Git/bin/bash.exe")) if os.name == "nt" else shutil.which("bash")
pytestmark = pytest.mark.skipif(not BASH or not Path(BASH).exists(), reason="bash is required for deploy fault simulation")

MOCK = r'''
current=true; backup=false; new=false
docker() {
  printf '%s\n' "$*" >> "$TEST_LOG"
  case "$1 $2" in
    'pull '*) return 0 ;;
    'volume create') return 0 ;;
    'container inspect')
      if [[ "$3" == hw6-meals ]]; then [[ "$current" == true ]]; else [[ "$backup" == true ]]; fi ;;
    'inspect --format') printf '%040d\n' 1 ;;
    'stop --time') return 0 ;;
    'rename hw6-meals')
      if [[ "$FAIL_STAGE" == rename ]]; then return 1; fi
      current=false; backup=true ;;
    'rename hw6-meals-previous') current=true; backup=false; new=false ;;
    'run -d')
      if [[ "$FAIL_STAGE" == run ]]; then return 1; fi
      current=true; new=true ;;
    'exec -e') [[ "$new" != true || "$FAIL_STAGE" != health ]] ;;
    'rm -f') current=false ;;
    'rm hw6-meals-previous') backup=false ;;
    'start hw6-meals') current=true ;;
    *) echo "Unexpected Docker call: $*" >&2; return 2 ;;
  esac
}
flock() { return 0; }
sleep() { return 0; }
source "$TEST_SCRIPT" "ghcr.io/magicjoy/hw6:2222222222222222222222222222222222222222" "2222222222222222222222222222222222222222"
'''


def simulate(tmp_path, stage):
    directory = tmp_path / "deploy"
    directory.mkdir()
    (directory / ".env").write_text("", encoding="utf-8")
    # Redirect only the working directory so tests never use the real HOME/hw6.
    script = tmp_path / "deploy-under-test.sh"
    script.write_text(SCRIPT.read_text(encoding="utf-8").replace('deploy_dir="$HOME/hw6"', 'deploy_dir="$TEST_DEPLOY_DIR"'), encoding="utf-8")
    log = tmp_path / "docker.log"
    env = dict(os.environ, TEST_DEPLOY_DIR=directory.as_posix(), TEST_SCRIPT=script.as_posix(), TEST_LOG=log.as_posix(), FAIL_STAGE=stage)
    result = subprocess.run([BASH, "-c", MOCK], env=env, capture_output=True, text=True, timeout=15)
    return result, log.read_text(encoding="utf-8")


def test_rename_failure_restarts_old_container_without_deleting_it(tmp_path):
    result, log = simulate(tmp_path, "rename")
    assert result.returncode == 1
    assert "start hw6-meals" in log
    assert "rm -f hw6-meals" not in log


@pytest.mark.parametrize("stage", ["run", "health"])
def test_failed_new_release_restores_previous_container(tmp_path, stage):
    result, log = simulate(tmp_path, stage)
    assert result.returncode == 1
    assert "rename hw6-meals-previous hw6-meals" in log
    assert "start hw6-meals" in log
    assert "Rolled back" in result.stdout


def test_success_verifies_health_before_removing_backup(tmp_path):
    result, log = simulate(tmp_path, "none")
    assert result.returncode == 0, result.stderr
    assert log.index("exec -e") < log.index("rm hw6-meals-previous")
    assert "Deployed and verified" in result.stdout
