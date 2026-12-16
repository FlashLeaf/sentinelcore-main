"""Blocked keywords match however the user spaces or punctuates them. The
'strict' policy listed "credit_card", which no one types, so it never fired."""
import pytest

from backend.policy.engine import PolicyEngine


@pytest.fixture(scope="module")
def engine():
    return PolicyEngine("backend/policy/rules.json")


@pytest.mark.parametrize("prompt", [
    "my credit card number is 4111",
    "my CREDIT-CARD number",
    "credit_card details",
    "credit   card",
    "credit\ncard",
])
def test_credit_card_is_blocked_under_strict(engine, prompt):
    allowed, reason = engine.is_allowed(prompt, "strict")
    assert not allowed
    assert "credit card" in reason


@pytest.mark.parametrize("prompt", ["bank-account details", "Bank_Account", "my secret_key"])
def test_multi_word_keywords_ignore_separators(engine, prompt):
    assert engine.is_allowed(prompt, "strict")[0] is False


def test_ordinary_prompt_is_allowed(engine):
    assert engine.is_allowed("what is the weather", "strict") == (True, None)


def test_strict_rules_spell_the_keyword_as_people_write_it():
    import json
    with open("backend/policy/rules.json") as f:
        keywords = json.load(f)["policies"]["strict"]["blocked_keywords"]
    assert "credit card" in keywords
    assert "credit_card" not in keywords
