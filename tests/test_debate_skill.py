"""The debate skill: up to five agents argue what SentinelCore should build next, and a
judge decides against the written goal. These tests keep the roles, their limits and
the rules that make the debate worth trusting."""
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
SKILL = ROOT / ".claude" / "skills" / "debate" / "SKILL.md"
AGENTS = ROOT / ".claude" / "agents"
ROLES = ("debate-researcher", "debate-advocate", "debate-critic", "debate-moderator", "debate-judge")


def frontmatter(path: Path) -> dict[str, str]:
    m = re.match(r"---\n(.*?)\n---\n", path.read_text(), flags=re.S)
    assert m, f"{path.name} has no frontmatter"
    return dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)


def tools(role: str) -> set[str]:
    return {t.strip() for t in frontmatter(AGENTS / f"{role}.md")["tools"].split(",")}


def test_the_skill_has_a_name_and_says_when_to_use_it():
    fm = frontmatter(SKILL)
    assert fm["name"] == "debate" and len(fm["description"]) > 60


def test_every_role_is_defined_and_used():
    for role in ROLES:
        fm = frontmatter(AGENTS / f"{role}.md")
        assert fm["name"] == role and fm.get("description") and fm.get("tools")
        assert role in SKILL.read_text(), f"the skill never calls {role}"


def test_no_debater_can_change_the_project_or_start_agents():
    for role in ROLES:
        for forbidden in ("Edit", "Bash", "Agent"):
            assert forbidden not in tools(role), f"{role} must not have {forbidden}"


def test_only_the_researcher_reads_the_web():
    assert {"WebSearch", "WebFetch"} <= tools("debate-researcher")
    for role in ROLES[1:]:
        assert not tools(role) & {"WebSearch", "WebFetch"}, f"{role} argues from the research, not the web"
        assert not any(t.startswith("mcp__") for t in tools(role))


def test_the_judge_decides_against_the_written_goal():
    assert (ROOT / "docs" / "GOAL.md").exists()
    for text in (SKILL.read_text(), (AGENTS / "debate-judge.md").read_text()):
        assert "docs/GOAL.md" in text


def test_the_rules_that_make_a_debate_trustworthy_are_written_down():
    text = SKILL.read_text().lower()
    assert "untrusted" in text
    assert "one small step" in text
    assert "no change today" in text
    assert "docs/decisions/" in text
    assert "the user approves" in text
