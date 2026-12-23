"""The benchmark's "no masking" rules: the same gateway with every protection off,
to measure the gateway apart from masking. A server uses them only when started
with POLICY_RULES_PATH pointing at the file; the shipped policies are unchanged."""
import json
from pathlib import Path

RULES = Path(__file__).parent.parent / "bench" / "rules-no-masking.json"


def test_the_no_masking_rules_are_valid():
    from backend.policy.schema import validate_rules
    validate_rules(json.loads(RULES.read_text()))


def test_the_no_masking_rules_mask_and_block_nothing():
    from backend.filter.pii_detector import PIIDetector
    from backend.policy.engine import PolicyEngine
    engine = PolicyEngine(str(RULES))
    text = "Mail priya@example.com, Aadhaar 2345 6789 0124, SSN 123-45-6789, my password"
    assert engine.is_allowed(text, "default")[0] is True
    result = PIIDetector(use_ner=False).redact_pii(text, engine.get_redaction_rules("default"), synthetic=False)
    assert result.redacted_text == text


def test_the_shipped_policies_have_no_unprotected_policy():
    shipped = json.loads((Path(__file__).parent.parent / "backend" / "policy" / "rules.json").read_text())
    for name, policy in shipped["policies"].items():
        assert any(policy["redaction_rules"].values()), f"policy '{name}' masks nothing"
