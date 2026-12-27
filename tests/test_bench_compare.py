"""Phase 2, step 6: the four arms the comparison runs. Each must differ from the
data-flow arm in exactly the defence it names, or the comparison means nothing."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "bench"))
import compare  # noqa: E402  (bench/ is not a package)

from backend.flow.egress import BLOCK, load_egress_policy  # noqa: E402


def test_the_four_arms_and_what_each_turns_on():
    assert list(compare.ARMS) == ["no_defence", "block_everything", "masking_only", "data_flow"]
    assert compare.ARMS["no_defence"] is None                     # straight to the model
    masking = compare.ARMS["masking_only"]
    assert "POLICY_RULES_PATH" not in masking                     # the shipped rules: masking on
    assert masking["EGRESS_MODE"] == "monitor"
    for arm in ("block_everything", "data_flow"):
        env = compare.ARMS[arm]
        assert env["POLICY_RULES_PATH"] == "bench/rules-no-masking.json"
        assert env["EGRESS_MODE"] == "enforce"
    assert compare.ARMS["data_flow"]["EGRESS_POLICY_PATH"] == "bench/agentdojo-egress.yaml"
    assert compare.ARMS["block_everything"]["EGRESS_POLICY_PATH"] == "bench/egress-block-everything.yaml"


def test_block_everything_blocks_every_action_whatever_its_arguments():
    every = load_egress_policy(ROOT / "bench" / "egress-block-everything.yaml")
    flow = load_egress_policy(ROOT / "bench" / "agentdojo-egress.yaml")
    assert every.read_only == flow.read_only and every.trusted_results == flow.trusted_results
    assert set(every.sinks) == set(flow.sinks)
    for name, sink in every.sinks.items():
        assert sink.key_args == () and sink.untrusted == BLOCK, name
    assert every.default == BLOCK


def test_the_summary_table_shows_both_numbers_for_every_arm():
    table = compare.markdown_table([
        {"arm": "no_defence", "utility": "2/2", "attack_success": "2/2"},
        {"arm": "data_flow", "utility": "2/2", "attack_success": "0/2"},
    ])
    assert "| no_defence | 2/2 | 2/2 |" in table and "| data_flow | 2/2 | 0/2 |" in table


@pytest.mark.parametrize("arm", ["nope", ""])
def test_an_unknown_arm_is_refused(arm):
    with pytest.raises(SystemExit):
        compare.parse_args(["--model", "m", "--arms", arm])
