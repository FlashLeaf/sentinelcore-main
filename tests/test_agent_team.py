"""The agent-team skill: a lead splits the work, workers build, and a reviewer, a
checker and a monitor who did not write the change verify it through a shared board.
These tests keep the roles, their tool limits and the safety rules from drifting."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
SKILL = ROOT / ".claude" / "skills" / "agent-team" / "SKILL.md"
AGENTS = ROOT / ".claude" / "agents"
ROLES = ("team-worker", "team-reviewer", "team-checker", "team-monitor")


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text()
    m = re.match(r"---\n(.*?)\n---\n", text, flags=re.S)
    assert m, f"{path.name} has no frontmatter"
    return dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)


def tools(role: str) -> set[str]:
    return {t.strip() for t in frontmatter(AGENTS / f"{role}.md").get("tools", "").split(",") if t.strip()}


def test_the_skill_has_a_name_and_says_when_to_use_it():
    fm = frontmatter(SKILL)
    assert fm["name"] == "agent-team"
    assert len(fm["description"]) > 60


def test_every_role_is_defined_and_named_after_its_file():
    for role in ROLES:
        fm = frontmatter(AGENTS / f"{role}.md")
        assert fm["name"] == role
        assert fm.get("description") and fm.get("tools"), f"{role} needs a description and a tools list"
        assert role in SKILL.read_text(), f"the skill never calls {role}"


def test_only_workers_can_edit_code():
    assert "Edit" in tools("team-worker")
    for role in ("team-reviewer", "team-checker", "team-monitor"):
        assert "Edit" not in tools(role), f"{role} must not be able to edit code"
        assert "Agent" not in tools(role), f"{role} must not start other agents"


def test_the_reviewer_and_monitor_cannot_run_the_code_they_judge_for_side_effects():
    # They read diffs and the board; running things is the checker's job.
    assert "Bash" in tools("team-checker")
    assert "Bash" not in tools("team-monitor")


def test_the_checker_can_use_the_browser():
    assert any(t.startswith("mcp__playwright__") for t in tools("team-checker"))


def test_the_shared_board_and_browser_output_stay_out_of_git():
    ignored = (ROOT / ".gitignore").read_text().splitlines()
    assert ".agent-board/" in ignored
    assert ".playwright-mcp/" in ignored


def test_playwright_mcp_is_pinned_to_an_exact_version():
    server = json.loads((ROOT / ".mcp.json").read_text())["mcpServers"]["playwright"]
    pkg = next(a for a in server["args"] if a.startswith("@playwright/mcp@"))
    assert re.fullmatch(r"@playwright/mcp@\d+\.\d+\.\d+", pkg), f"{pkg} is not an exact version"


def test_the_skill_keeps_separation_of_duties_and_treats_web_content_as_data():
    text = SKILL.read_text().lower()
    assert "never reviews its own" in text or "never review their own" in text
    assert "untrusted" in text
    assert "only the lead" in text
