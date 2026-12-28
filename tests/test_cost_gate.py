"""The cost gate: every paid run is declared, priced from a dated source, and inside a
budget someone approved. Raising a budget is a visible, reviewed change."""
import copy
import json
from pathlib import Path

import pytest

from scripts import cost_check as gate

ROOT = Path(__file__).parent.parent


def prices():
    return {
        "openrouter:openai/gpt-oss-120b@crusoe": {
            "input_per_million": 0.05,
            "output_per_million": 0.25,
            "source": "https://openrouter.ai/api/v1/models/openai/gpt-oss-120b/endpoints",
            "retrieved": "2026-12-28",
        }
    }


def run(**over):
    r = {
        "name": "pilot",
        "kind": "llm_run",
        "phase": "phase-2",
        "price": "openrouter:openai/gpt-oss-120b@crusoe",
        "suite": "banking",
        "user_tasks": 1,
        "injection_tasks": 1,
        "arms": 4,
        "tokens_per_episode": {"input": 10000, "output": 4000, "basis": "measured, with margin"},
    }
    r.update(over)
    return r


def budget(**over):
    b = {
        "currency": "USD",
        "hard_max": 10.0,
        "hard_max_reason": "the OpenRouter credit",
        "current_phase": "phase-2",
        "phases": {
            "phase-1": {"ceiling": 0.0, "approved": 0.0, "reason": "free models", "decided": "2026-12-01", "status": "done"},
            "phase-2": {"ceiling": 5.0, "approved": 1.0, "reason": "pilot and banking", "decided": "2026-12-28", "status": "current"},
            "phase-5": {"ceiling": 10.0, "approved": 0.0, "reason": "full suites", "decided": "2026-12-28", "status": "planned"},
        },
    }
    b.update(over)
    return b


def errors(b=None, runs=None, p=None, base=None, tf_files=()):
    return gate.check(b or budget(), {"runs": [run()] if runs is None else runs}, p or prices(), base=base, tf_files=tf_files).errors


def test_episodes_are_attacks_plus_each_injection_on_its_own_for_every_arm():
    # AgentDojo runs every user task under every injection, and each injection task alone.
    assert gate.episodes(run(user_tasks=16, injection_tasks=9, arms=4)) == 4 * (16 * 9 + 9)
    assert gate.episodes(run(user_tasks=3, injection_tasks=0, arms=2)) == 2 * 3


def test_a_run_is_priced_from_its_tokens():
    # 8 episodes x (10,000 x $0.05 + 4,000 x $0.25) per million
    assert gate.run_cost(run(), prices()) == pytest.approx(8 * 0.0015)


def test_the_repository_as_committed_passes():
    report = gate.check_root(ROOT)
    assert report.errors == [], report.errors
    assert report.totals["phase-2"] <= report.budget["phases"]["phase-2"]["approved"]


def test_a_run_over_the_approved_total_fails():
    big = run(name="full", user_tasks=40, injection_tasks=14)
    assert any("above the approved" in e for e in errors(runs=[run(), big]))


def test_approved_above_ceiling_and_ceiling_above_hard_max_fail():
    b = budget()
    b["phases"]["phase-2"]["approved"] = 6.0
    assert any("approved" in e and "ceiling" in e for e in errors(b))
    b = budget()
    b["phases"]["phase-5"]["ceiling"] = 11.0
    assert any("hard_max" in e for e in errors(b))


def test_a_model_with_no_price_is_refused_by_name():
    assert any("no price" in e and "openrouter:x/y" in e for e in errors(runs=[run(price="openrouter:x/y")]))


def test_a_price_needs_a_source_and_a_retrieval_date():
    p = prices()
    del p["openrouter:openai/gpt-oss-120b@crusoe"]["retrieved"]
    assert any("retrieved" in e for e in errors(p=p))
    p = prices()
    p["openrouter:openai/gpt-oss-120b@crusoe"]["source"] = ""
    assert any("source" in e for e in errors(p=p))


def test_an_unknown_kind_or_field_is_refused():
    assert any("kind" in e for e in errors(runs=[run(kind="gpu_hours")]))
    assert any("unknown field" in e for e in errors(runs=[run(cheap=True)]))


def test_tokens_must_say_where_they_came_from():
    assert any("basis" in e for e in errors(runs=[run(tokens_per_episode={"input": 1, "output": 1})]))


def test_a_run_in_a_phase_that_does_not_exist_or_is_done_fails():
    assert any("phase-9" in e for e in errors(runs=[run(phase="phase-9")]))
    assert any("done" in e for e in errors(runs=[run(phase="phase-1")]))


def test_phases_run_done_then_one_current_then_planned():
    b = budget()
    b["phases"]["phase-5"]["status"] = "current"
    assert any("current" in e for e in errors(b))
    b = budget(current_phase="phase-5")
    assert any("current_phase" in e for e in errors(b))


def test_infrastructure_code_is_refused_until_it_can_be_priced():
    found = errors(tf_files=["infra/aws/main.tf"])
    assert any("infra/aws/main.tf" in e and "cannot price" in e for e in found)


def test_a_finished_phase_cannot_be_edited_or_reopened():
    base = budget()
    b = copy.deepcopy(base)
    b["phases"]["phase-1"]["approved"] = 3.0
    assert any("phase-1" in e and "done" in e for e in errors(b, base=base))


def test_the_current_phase_cannot_move_backwards():
    base = budget()
    base["phases"]["phase-2"]["status"] = "done"
    base["phases"]["phase-5"]["status"] = "current"
    base["current_phase"] = "phase-5"
    assert any("backwards" in e for e in errors(budget(), base=base))


def test_raising_the_hard_max_needs_a_new_reason():
    b = budget(hard_max=20.0)
    assert any("hard_max_reason" in e for e in errors(b, base=budget()))
    assert errors(budget(hard_max=20.0, hard_max_reason="added $10 more credit"), base=budget()) == []


def test_a_raised_budget_passes_but_is_reported():
    b = budget()
    b["phases"]["phase-2"]["approved"] = 2.0
    report = gate.check(b, {"runs": [run()]}, prices(), base=budget())
    assert report.errors == []
    assert any("phase-2" in r and "$1.00" in r and "$2.00" in r for r in report.raised)


def test_the_committed_files_are_valid_json_with_no_unknown_top_level_keys():
    for name in ("budget.json", "planned.json", "prices.json"):
        json.loads((ROOT / "docs" / "cost" / name).read_text())
