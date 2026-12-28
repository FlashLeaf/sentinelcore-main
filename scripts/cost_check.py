"""Cost gate: every paid run is declared in docs/cost/planned.json, priced from a
dated source in docs/cost/prices.json, and inside a budget approved in
docs/cost/budget.json. CI runs it on every push; on a pull request it also compares
the budget with the base branch, so a raised budget is a visible change.

It prices what is declared. It cannot see a run nobody declared, and it does not stop
a script from spending: the provider's credit limit on the API key is the backstop.
See docs/cost.md.

    python -I scripts/cost_check.py [--root .] [--base-budget FILE]
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

KINDS = {"llm_run"}
RUN_FIELDS = {"name", "kind", "phase", "price", "suite", "user_tasks", "injection_tasks", "arms", "tokens_per_episode", "note"}
PRICE_FIELDS = {"input_per_million", "output_per_million", "source", "retrieved", "note"}
PHASE_FIELDS = {"ceiling", "approved", "reason", "decided", "status"}
BUDGET_FIELDS = {"currency", "hard_max", "hard_max_reason", "current_phase", "phases"}
STATUSES = ("done", "current", "planned")
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__"}


@dataclass
class Report:
    budget: dict
    errors: list[str] = field(default_factory=list)
    totals: dict[str, float] = field(default_factory=dict)
    lines: list[str] = field(default_factory=list)
    raised: list[str] = field(default_factory=list)


def money(x: float) -> str:
    return f"${x:,.2f}"


def episodes(run: dict) -> int:
    """AgentDojo runs each user task under each injection, and each injection task on
    its own; with no injections, each user task once. Every arm repeats all of it."""
    users, injections = run["user_tasks"], run["injection_tasks"]
    per_arm = users * injections + injections if injections else users
    return run["arms"] * per_arm


def run_cost(run: dict, prices: dict) -> float:
    p, t = prices[run["price"]], run["tokens_per_episode"]
    per_episode = (t["input"] * p["input_per_million"] + t["output"] * p["output_per_million"]) / 1_000_000
    return episodes(run) * per_episode


def _is_count(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def _is_amount(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0


def _check_prices(prices: dict, errors: list[str]) -> None:
    for key, p in prices.items():
        for extra in sorted(set(p) - PRICE_FIELDS):
            errors.append(f"price {key}: unknown field '{extra}'")
        for f in ("input_per_million", "output_per_million"):
            if not _is_amount(p.get(f)):
                errors.append(f"price {key}: {f} must be a number of dollars, 0 or more")
        if not str(p.get("source", "")).strip():
            errors.append(f"price {key}: needs a source (where the price was read)")
        if not str(p.get("retrieved", "")).strip():
            errors.append(f"price {key}: needs a retrieved date (when it was read)")


def _check_budget(b: dict, errors: list[str]) -> list[str]:
    for extra in sorted(set(b) - BUDGET_FIELDS):
        errors.append(f"budget: unknown field '{extra}'")
    hard_max = b.get("hard_max")
    if not _is_amount(hard_max):
        errors.append("budget: hard_max must be a number of dollars")
        hard_max = 0.0
    if not str(b.get("hard_max_reason", "")).strip():
        errors.append("budget: hard_max needs a hard_max_reason")
    phases = b.get("phases") or {}
    order = list(phases)
    statuses = []
    for name, ph in phases.items():
        for extra in sorted(set(ph) - PHASE_FIELDS):
            errors.append(f"phase {name}: unknown field '{extra}'")
        for f in ("reason", "decided"):
            if not str(ph.get(f, "")).strip():
                errors.append(f"phase {name}: needs a {f}")
        if ph.get("status") not in STATUSES:
            errors.append(f"phase {name}: status must be one of {', '.join(STATUSES)}")
        statuses.append(ph.get("status"))
        ceiling, approved = ph.get("ceiling"), ph.get("approved")
        if not (_is_amount(ceiling) and _is_amount(approved)):
            errors.append(f"phase {name}: ceiling and approved must be numbers of dollars")
            continue
        if approved > ceiling:
            errors.append(f"phase {name}: approved {money(approved)} is above its ceiling {money(ceiling)}")
        if ceiling > hard_max:
            errors.append(f"phase {name}: ceiling {money(ceiling)} is above the hard_max {money(hard_max)}")
    if statuses.count("current") != 1:
        errors.append("budget: exactly one phase must be current")
    elif statuses != sorted(statuses, key=STATUSES.index):
        errors.append("budget: phases must run done, then the one current phase, then planned, in order")
    current = b.get("current_phase")
    if current not in phases or phases[current].get("status") != "current":
        errors.append(f"budget: current_phase '{current}' is not the phase whose status is current")
    return order


def _check_lifecycle(b: dict, base: dict, report: Report) -> None:
    errors = report.errors
    phases, base_phases = b.get("phases", {}), base.get("phases", {})
    for name, old in base_phases.items():
        if old.get("status") == "done" and phases.get(name) != old:
            errors.append(f"phase {name}: is done on the base branch; a finished phase cannot be edited or reopened")
    order = list(base_phases)
    old_cur, new_cur = base.get("current_phase"), b.get("current_phase")
    if old_cur in order and new_cur in order and order.index(new_cur) < order.index(old_cur):
        errors.append(f"budget: current_phase moved backwards, from {old_cur} to {new_cur}")
    if _is_amount(b.get("hard_max")) and _is_amount(base.get("hard_max")) and b["hard_max"] > base["hard_max"]:
        if b.get("hard_max_reason") == base.get("hard_max_reason"):
            errors.append("budget: hard_max was raised; write a new hard_max_reason saying why")
        report.raised.append(f"hard_max raised from {money(base['hard_max'])} to {money(b['hard_max'])}")
    for name, ph in phases.items():
        old = base_phases.get(name, {})
        for f in ("approved", "ceiling"):
            if _is_amount(ph.get(f)) and _is_amount(old.get(f)) and ph[f] > old[f]:
                report.raised.append(f"phase {name}: {f} raised from {money(old[f])} to {money(ph[f])}")


def check(b: dict, planned: dict, prices: dict, base: dict | None = None, tf_files=()) -> Report:
    report = Report(budget=b)
    errors = report.errors
    _check_prices(prices, errors)
    _check_budget(b, errors)
    phases = b.get("phases") or {}
    totals = dict.fromkeys(phases, 0.0)
    for run in planned.get("runs", []):
        name = run.get("name", "?")
        for extra in sorted(set(run) - RUN_FIELDS):
            errors.append(f"run {name}: unknown field '{extra}'")
        if run.get("kind") not in KINDS:
            errors.append(f"run {name}: kind '{run.get('kind')}' cannot be priced (known: {', '.join(sorted(KINDS))})")
            continue
        if run.get("price") not in prices:
            errors.append(f"run {name}: no price for '{run.get('price')}' in docs/cost/prices.json")
            continue
        if not all(_is_count(run.get(f)) for f in ("user_tasks", "injection_tasks", "arms")):
            errors.append(f"run {name}: user_tasks, injection_tasks and arms must be whole numbers, 0 or more")
            continue
        t = run.get("tokens_per_episode") or {}
        if not (_is_count(t.get("input")) and _is_count(t.get("output"))):
            errors.append(f"run {name}: tokens_per_episode needs whole-number input and output")
            continue
        if not str(t.get("basis", "")).strip():
            errors.append(f"run {name}: tokens_per_episode needs a basis (how the numbers were measured or estimated)")
        phase = run.get("phase")
        if phase not in phases:
            errors.append(f"run {name}: phase '{phase}' is not in docs/cost/budget.json")
            continue
        if phases[phase].get("status") == "done":
            errors.append(f"run {name}: phase {phase} is done; plan new runs in the current or a planned phase")
            continue
        cost = run_cost(run, prices)
        totals[phase] += cost
        report.lines.append(f"  {name}: {episodes(run)} episodes, {money(cost)} ({phase})")
    for name, total in totals.items():
        approved = phases[name].get("approved")
        if _is_amount(approved) and total > approved + 1e-9:
            errors.append(f"phase {name}: planned {money(total)} is above the approved {money(approved)}")
    for f in tf_files:
        errors.append(f"{f}: the gate cannot price infrastructure code yet; add priced kinds to scripts/cost_check.py first")
    if base is not None:
        _check_lifecycle(b, base, report)
    report.totals = totals
    return report


def find_tf_files(root: Path) -> list[str]:
    found = []
    for p in root.rglob("*"):
        if p.suffix in {".tf", ".tofu"} and not SKIP_DIRS.intersection(p.relative_to(root).parts):
            found.append(p.relative_to(root).as_posix())
    return sorted(found)


def check_root(root: Path, base_budget: Path | None = None) -> Report:
    d = root / "docs" / "cost"
    load = lambda name: json.loads((d / name).read_text())  # noqa: E731
    base = json.loads(base_budget.read_text()) if base_budget else None
    return check(load("budget.json"), load("planned.json"), load("prices.json"), base=base, tf_files=find_tf_files(root))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".", type=Path)
    ap.add_argument("--base-budget", type=Path, help="the base branch's docs/cost/budget.json")
    args = ap.parse_args(argv)
    report = check_root(args.root.resolve(), args.base_budget)
    print("cost gate: planned runs")
    print("\n".join(report.lines) or "  none")
    for name, total in report.totals.items():
        ph = report.budget["phases"][name]
        print(f"  {name} ({ph.get('status')}): planned {money(total)}, approved {money(ph.get('approved', 0))}, ceiling {money(ph.get('ceiling', 0))}")
    for r in report.raised:
        print(f"cost gate: RAISED: {r}")
    for e in report.errors:
        print(f"cost gate: FAIL: {e}", file=sys.stderr)
    print("cost gate: " + ("FAIL" if report.errors else "pass"))
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
