"""The benchmark runbook: its sections come in the order a run happens, the credit
limit it advises is no more than what phase 2 approved, it refuses a paid run
without the provider pin, and every repository path it names in backticks exists,
so a tired reader is never sent to a missing file."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
RUNBOOK = ROOT / "docs" / "runbooks" / "benchmark.md"
SECTIONS = [
    "Before you start",
    "Run the pilot",
    "Check the pilot",
    "Run the full comparison",
    "Stop a run",
    "After the run",
    "When something goes wrong",
]
FILE_SUFFIXES = (".py", ".md", ".json", ".yaml", ".yml", ".txt", ".sh", ".toml", ".ini", ".cfg")


def text() -> str:
    return RUNBOOK.read_text(encoding="utf-8")


def paragraphs(markdown: str) -> list[str]:
    return re.split(r"\n\s*\n", markdown)


def inline_code(markdown: str) -> list[str]:
    without_fences = re.sub(r"^```.*?^```", "", markdown, flags=re.M | re.S)
    return re.findall(r"`([^`\n]+)`", without_fences)


def looks_like_repo_path(span: str) -> bool:
    if any(c.isspace() for c in span) or "://" in span or span.startswith(("-", "$")):
        return False
    top = {p.name for p in ROOT.iterdir() if p.name != ".git"}
    return span.split("/")[0] in top or span.endswith(FILE_SUFFIXES)


def test_sections_in_order():
    headings = re.findall(r"^## (.+?)\s*$", text(), flags=re.M)
    assert [h for h in headings if h in SECTIONS] == SECTIONS


def test_credit_limit_is_within_the_phase_2_approved_amount():
    budget = json.loads((ROOT / "docs" / "cost" / "budget.json").read_text(encoding="utf-8"))
    approved = budget["phases"]["phase-2"]["approved"]
    about_limit = [p for p in paragraphs(text()) if "credit limit" in p.lower()]
    amounts = [float(a.replace(",", "")) for p in about_limit
               for a in re.findall(r"\$(\d[\d,]*(?:\.\d+)?)", p)]
    assert amounts, "the runbook must give the credit limit as a dollar amount"
    assert max(amounts) <= approved, (
        f"a credit limit paragraph names ${max(amounts)}, above phase 2's approved ${approved}")


def test_no_paid_run_without_the_provider_pin():
    needed = ("do not start a paid run", "--provider", "claude/compare-runs")
    assert any(all(n in p.lower() for n in needed) for p in paragraphs(text())), (
        "one paragraph must say not to start a paid run until --provider from claude/compare-runs is on the branch")


def test_backticked_repository_paths_exist():
    paths = [s for s in inline_code(text()) if looks_like_repo_path(s)]
    assert paths, "expected the runbook to name repository files"
    missing = sorted({p for p in paths if not (ROOT / p.rstrip("/")).exists()})
    assert not missing, f"paths named in the runbook that do not exist on this branch: {missing}"


def test_path_check_recognises_paths_and_skips_model_ids_and_urls():
    assert looks_like_repo_path("bench/compare.py")
    assert looks_like_repo_path("planned.json")
    assert not looks_like_repo_path("openai/gpt-oss-120b")
    assert not looks_like_repo_path("https://openrouter.ai/settings/keys")
    assert not looks_like_repo_path("python -I scripts/cost_check.py")
