"""The explain skill: every merged change is written up for someone who knows the
words but not the code, and checked for accuracy by an agent that did not write it."""
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
SKILL = ROOT / ".claude" / "skills" / "explain" / "SKILL.md"
AGENTS = ROOT / ".claude" / "agents"
ROLES = ("explainer", "explain-checker")
SECTIONS = (
    "In one sentence",
    "The problem, in everyday terms",
    "What we changed",
    "How it works, step by step",
    "How we know it works",
    "Words to know",
    "Say it in an interview",
    "Test yourself",
)


def frontmatter(path: Path) -> dict[str, str]:
    m = re.match(r"---\n(.*?)\n---\n", path.read_text(), flags=re.S)
    assert m, f"{path.name} has no frontmatter"
    return dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)


def tools(role: str) -> set[str]:
    return {t.strip() for t in frontmatter(AGENTS / f"{role}.md")["tools"].split(",")}


def test_the_skill_has_a_name_and_says_when_to_use_it():
    fm = frontmatter(SKILL)
    assert fm["name"] == "explain" and len(fm["description"]) > 60


def test_both_roles_are_defined_used_and_read_only():
    for role in ROLES:
        fm = frontmatter(AGENTS / f"{role}.md")
        assert fm["name"] == role and fm.get("description")
        assert role in SKILL.read_text()
        assert not tools(role) & {"Edit", "Bash", "Agent", "WebSearch", "WebFetch"}, f"{role} only reads the repository and writes its file"


def test_every_explanation_has_the_same_sections_in_order():
    text = SKILL.read_text()
    positions = [text.find(f"## {s}") for s in SECTIONS]
    assert -1 not in positions, f"missing: {[s for s, p in zip(SECTIONS, positions, strict=True) if p == -1]}"
    assert positions == sorted(positions), "the sections must be listed in this order"


def test_the_checker_checks_claims_against_the_code():
    text = (AGENTS / "explain-checker.md").read_text().lower()
    assert "file and line" in text
    assert "did not write" in text


def test_explanations_have_a_home_and_an_index():
    assert (ROOT / "docs" / "explained" / "README.md").exists()
    assert "docs/explained/" in SKILL.read_text()
