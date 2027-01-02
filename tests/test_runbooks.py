"""The benchmark runbook: its sections come in the order a run happens, the credit
limit it advises is no more than what phase 2 approved, it refuses a paid run
without the provider pin, and every repository path it names in backticks exists,
so a tired reader is never sent to a missing file. Its episode and dollar figures
are the ones the cost gate computes from docs/cost/planned.json, so changing the plan
without changing the runbook fails here."""
import json
import re
from pathlib import Path

from scripts import cost_check as gate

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


def sections(markdown: str) -> dict[str, str]:
    parts = re.split(r"^## (.+?)\s*$", markdown, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def figure_mismatches(markdown: str, root: Path = ROOT) -> list[str]:
    """Each planned run's episodes and dollars, as the gate prices them, against the
    runbook: the summary '`name` (N episodes, planned at $X)', and every 'N episodes'
    or 'Divide by N' in the section about that run."""
    d = root / "docs" / "cost"
    planned = json.loads((d / "planned.json").read_text(encoding="utf-8"))
    prices = json.loads((d / "prices.json").read_text(encoding="utf-8"))
    runs = {r["name"]: r for r in planned["runs"]}
    section_of = {"pilot-banking": ("Run the pilot", "Check the pilot"),
                  "compare-banking": ("Run the full comparison",)}
    assert set(section_of) == set(runs), f"runs in planned.json changed: {sorted(runs)}; update the runbook and this test"
    body, problems = sections(markdown), []
    for name, run in runs.items():
        want_n, want_cost = gate.episodes(run), gate.money(gate.run_cost(run, prices))
        found = re.findall(rf"`{re.escape(name)}`\s+\((\d[\d,]*)\s+episodes,\s+planned\s+at\s+(\$[\d,]+\.\d\d)\)", markdown)
        if not found:
            problems.append(f"{name}: no '`{name}` (N episodes, planned at $X)' summary")
        for n, cost in found:
            if int(n.replace(",", "")) != want_n or cost != want_cost:
                problems.append(f"{name}: runbook says {n} episodes at {cost}; the gate says {want_n} at {want_cost}")
        for title in section_of[name]:
            for n in re.findall(r"(\d[\d,]*) episodes|Divide by (\d[\d,]*)", body.get(title, "")):
                n = int("".join(n).replace(",", ""))
                if n != want_n:
                    problems.append(f"{name}: '{title}' says {n} episodes; the gate says {want_n}")
    return problems


def test_run_figures_match_the_cost_gate():
    problems = figure_mismatches(text())
    assert not problems, "; ".join(problems)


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


def steps(section: str) -> list[str]:
    """The numbered steps of a section, each with its indented text and code."""
    return [s for s in re.split(r"^(?=\d+\. )", section, flags=re.M) if re.match(r"\d+\. ", s)]


def test_pin_check_does_not_blame_a_missing_environment():
    """bench/compare.py imports only the standard library and runs the runner as its
    own process, so its --help works in any Python: an import error cannot come from
    it, and the pin check must not tell the reader how to read one."""
    pin = [s for s in steps(sections(text())["Before you start"]) if "compare.py --help" in s]
    assert len(pin) == 1, "one step must check bench/compare.py --help for --provider"
    assert not re.search(r"ImportError|ModuleNotFoundError|No module named", pin[0]), (
        "the pin check step must not say an import error means the environment is not set up")


def test_environment_is_checked_with_an_agentdojo_import():
    before = steps(sections(text())["Before you start"])
    env = [s for s in before if 'python -c "import agentdojo"' in s]
    assert len(env) == 1, 'one step must check the dojo environment with python -c "import agentdojo"'
    assert "dojo/bin/activate" in env[0] and "No module named 'agentdojo'" in env[0]
    made = [s for s in before if "python -m venv dojo" in s]
    assert made and before.index(made[0]) < before.index(env[0]), (
        "the step that creates dojo must come before the step that checks it")


def test_pip_install_runs_before_the_key_is_in_the_shell():
    """A package's install or build script can read the environment, so no step that
    runs pip install may come after the step that puts the API key in the shell."""
    before = steps(sections(text())["Before you start"])
    installs = [i for i, s in enumerate(before) if "pip install" in s]
    sets_key = re.compile(r"read -rs|export OPENROUTER_API_KEY|OPENROUTER_API_KEY=")
    keys = [i for i, s in enumerate(before) if sets_key.search(s)]
    assert installs and keys, "Before you start must install the environments and set the key"
    assert max(installs) < min(keys), (
        f"step {max(installs) + 1} runs pip install after step {min(keys) + 1} sets the key")


def test_step_3_first_checks_the_shell_holds_no_key():
    """A key left in the shell (a profile, an earlier run, or UPSTREAM_API_KEY from
    .env) would be readable by the install scripts step 3 runs, so step 3 checks for
    one before installing anything."""
    step3 = steps(sections(text())["Before you start"])[2]
    check = "env | grep -oE '^(OPENROUTER|UPSTREAM|BASELINE|OPENAI)_API_KEY='"
    assert check in step3, f"step 3 must check `{check}` prints nothing"
    assert step3.index(check) < step3.index("pip install -r"), "the key check must come before pip install"
    assert ".env" in step3 and "UPSTREAM_API_KEY" in step3


def test_no_command_in_the_runbook_prints_a_key():
    """The check for a key must not show the key: printenv and a plain grep of .env
    print the value into scrollback, logs and transcripts. Only names may be printed."""
    body = text()
    assert "printenv" not in body, "printenv prints a key's value; print only the names"
    for line in body.splitlines():
        if ".env" in line and "grep" in line and "_API_KEY" in line:
            assert "grep -q" in line, f"this grep would print the key: {line.strip()}"


def test_cloud_session_key_is_described_as_proxy_injected():
    """In a Claude cloud session the key saved through the credential form is added by
    the network proxy, not put in a secret store the shell reads."""
    t = text()
    assert "secret store in the session settings" not in " ".join(t.split())
    assert "OPENROUTER_API_KEY=proxy-injected" in t
