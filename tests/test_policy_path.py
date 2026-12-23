"""The policy rules are found from the repository, not from the folder the server
happens to start in, and a missing rules file stops start-up instead of silently
leaving one built-in policy."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from backend.policy.engine import PolicyEngine

REPO_ROOT = Path(__file__).parent.parent


def test_a_relative_path_is_read_from_the_repository_wherever_the_server_starts(tmp_path):
    env = {**os.environ, "POLICY_RULES_PATH": "backend/policy/rules.json", "PYTHONPATH": str(REPO_ROOT)}
    out = subprocess.run(
        [sys.executable, "-c", "from backend.policy.engine import policy_engine as p; print(sorted(p.get_available_policies()))"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "['default', 'open', 'strict']"


def test_a_missing_rules_file_stops_start_up(tmp_path):
    env = {**os.environ, "POLICY_RULES_PATH": str(tmp_path / "nope.json"), "PYTHONPATH": str(REPO_ROOT)}
    out = subprocess.run(
        [sys.executable, "-c", "import backend.policy.engine"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
    )
    assert out.returncode != 0
    assert "nope.json" in out.stderr and "POLICY_RULES_PATH" in out.stderr


def test_a_missing_file_is_an_error_not_a_fallback(tmp_path):
    with pytest.raises(FileNotFoundError, match="POLICY_RULES_PATH"):
        PolicyEngine(str(tmp_path / "nope.json"))


def test_no_path_still_gives_the_built_in_policy():
    assert PolicyEngine().get_available_policies() == ["default"]
