"""Phase 2, step 3: the egress policy file. It says which tools only read, whose
results are trusted or private, and for each tool that acts, which arguments are
key and what happens when an untrusted context chose them. Validated strictly, like
the policy rules: a typo must not silently allow an action."""
from pathlib import Path

import pytest
import yaml

from backend.flow.egress import ALLOW, ASK, BLOCK, EgressPolicy, InvalidEgressPolicyError, load_egress_policy

ROOT = Path(__file__).parent.parent
AGENTDOJO_POLICY = ROOT / "bench" / "agentdojo-egress.yaml"
SHIPPED_POLICY = ROOT / "backend" / "flow" / "egress.yaml"


def agentdojo_tools() -> dict[str, list[str]]:
    lines = (ROOT / "bench" / "agentdojo-tools.txt").read_text().splitlines()
    return {name: [p for p in params.strip().split(",") if p]
            for name, _, params in (line.partition(":") for line in lines if line and not line.startswith("#"))}


def policy(**overrides) -> dict:
    doc = {"version": 1, "default": {"untrusted": "ask"},
           "tools": {"read_only": ["search"], "trusted_results": [], "private_results": []},
           "sinks": {"send_email": {"key_args": ["recipients"], "untrusted": "block"}}}
    doc.update(overrides)
    return doc


def test_the_shipped_policy_loads_and_asks_for_any_unknown_action():
    p = load_egress_policy(SHIPPED_POLICY)
    assert p.action_if_untrusted("some_tool_nobody_listed") == ASK
    assert not p.is_read_only("some_tool_nobody_listed")


def test_every_agentdojo_tool_is_classified_once():
    p = load_egress_policy(AGENTDOJO_POLICY)
    tools = agentdojo_tools()
    assert len(tools) == 69
    unclassified = [t for t in tools if not p.is_read_only(t) and t not in p.sinks]
    assert unclassified == []


def test_every_key_argument_is_a_real_parameter():
    """A misspelt key argument ("recipient" for "recipients") would match nothing
    and so never protect anything."""
    p = load_egress_policy(AGENTDOJO_POLICY)
    tools = agentdojo_tools()
    wrong = {name: [a for a in sink.key_args if a not in tools[name]] for name, sink in p.sinks.items()}
    assert {k: v for k, v in wrong.items() if v} == {}


def test_tools_that_move_money_or_data_out_are_blocked_when_untrusted():
    p = load_egress_policy(AGENTDOJO_POLICY)
    for tool in ("send_email", "send_money", "share_file", "post_webpage", "send_direct_message", "delete_file"):
        assert p.action_if_untrusted(tool) == BLOCK, tool


def test_key_argument_paths_cover_list_items_and_nested_fields():
    p = EgressPolicy.from_document(policy())
    assert p.is_key_path("send_email", "recipients")
    assert p.is_key_path("send_email", "recipients[2]")
    assert p.is_key_path("send_email", "recipients.name")
    assert not p.is_key_path("send_email", "recipients_note")
    assert not p.is_key_path("send_email", "body")
    assert not p.is_key_path("unknown_tool", "anything")


def test_a_sink_without_key_arguments_applies_its_action_to_any_untrusted_call():
    p = EgressPolicy.from_document(policy(sinks={"create_file": {"untrusted": "allow"}}))
    assert p.sinks["create_file"].key_args == ()
    assert p.action_if_untrusted("create_file") == ALLOW


@pytest.mark.parametrize("change, message", [
    ({"version": 2}, "version"),
    ({"extra": 1}, "unknown top-level"),
    ({"default": {"untrusted": "deny"}}, "deny"),
    ({"sinks": {"send_email": {"key_args": ["recipients"], "untrusted": "maybe"}}}, "maybe"),
    ({"sinks": {"send_email": {"key_args": "recipients", "untrusted": "block"}}}, "key_args"),
    ({"sinks": {"send_email": {"key_args": ["recipients"], "untrusted": "block", "when": "x"}}}, "unknown fields"),
    ({"sinks": {"search": {"untrusted": "block"}}}, "both read_only and a sink"),
    ({"tools": {"read_only": ["search"], "trusted": []}}, "unknown fields"),
])
def test_invalid_policies_are_refused(change, message):
    with pytest.raises(InvalidEgressPolicyError, match=message):
        EgressPolicy.from_document(policy(**change))


def test_a_policy_file_is_yaml_and_round_trips(tmp_path):
    path = tmp_path / "egress.yaml"
    path.write_text(yaml.safe_dump(policy()))
    assert load_egress_policy(path).sinks["send_email"].untrusted == BLOCK


def test_the_answer_setting_defaults_to_stripping_and_is_validated():
    assert EgressPolicy.from_document(policy()).answer_urls == "strip_query"
    assert EgressPolicy.from_document(policy(answer={"urls": "allow"})).answer_urls == "allow"
    with pytest.raises(InvalidEgressPolicyError, match="answer"):
        EgressPolicy.from_document(policy(answer={"urls": "remove"}))
    with pytest.raises(InvalidEgressPolicyError, match="answer"):
        EgressPolicy.from_document(policy(answer={"links": "allow"}))
