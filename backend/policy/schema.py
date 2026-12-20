"""Checks a policy rules document before it is used or saved.

Strict on purpose: a typo such as "e_mail" or a TTL of "24" (a string) would
otherwise be accepted and silently do nothing.
"""

PII_TYPES = {"email", "ssn", "phone", "credit_card", "person_names", "ip_address",
             "aadhaar", "pan", "passport", "bank_account", "ifsc"}
POLICY_FIELDS = {"ttl_hours", "redaction_rules", "blocked_keywords"}
MAX_TTL_HOURS = 24 * 365


class InvalidRulesError(ValueError):
    pass


def validate_rules(rules) -> None:
    """Raise InvalidRulesError naming the first problem found."""
    if not isinstance(rules, dict):
        raise InvalidRulesError("rules must be a JSON object")
    unknown = set(rules) - {"version", "policies"}
    if unknown:
        raise InvalidRulesError(f"unknown top-level fields: {sorted(unknown)}")
    if "version" in rules and not isinstance(rules["version"], str):
        raise InvalidRulesError("version must be a string")
    policies = rules.get("policies")
    if not isinstance(policies, dict) or not policies:
        raise InvalidRulesError("policies must be a non-empty object")
    if "default" not in policies:
        raise InvalidRulesError("a 'default' policy is required")
    for name, policy in policies.items():
        _validate_policy(name, policy)


def _validate_policy(name, policy) -> None:
    where = f"policy '{name}'"
    if not name or not isinstance(policy, dict):
        raise InvalidRulesError(f"{where} must be an object with a non-empty name")
    unknown = set(policy) - POLICY_FIELDS
    if unknown:
        raise InvalidRulesError(f"{where}: unknown fields {sorted(unknown)}")
    missing = POLICY_FIELDS - set(policy)
    if missing:
        raise InvalidRulesError(f"{where}: missing fields {sorted(missing)}")

    ttl = policy["ttl_hours"]
    if type(ttl) is not int or not 1 <= ttl <= MAX_TTL_HOURS:
        raise InvalidRulesError(f"{where}: ttl_hours must be a whole number from 1 to {MAX_TTL_HOURS}")

    redaction = policy["redaction_rules"]
    if not isinstance(redaction, dict):
        raise InvalidRulesError(f"{where}: redaction_rules must be an object")
    unknown = set(redaction) - PII_TYPES
    if unknown:
        raise InvalidRulesError(f"{where}: unknown PII types {sorted(unknown)}; known: {sorted(PII_TYPES)}")
    if any(type(v) is not bool for v in redaction.values()):
        raise InvalidRulesError(f"{where}: redaction_rules values must be true or false")

    keywords = policy["blocked_keywords"]
    if not isinstance(keywords, list) or any(not isinstance(k, str) or not k.strip() for k in keywords):
        raise InvalidRulesError(f"{where}: blocked_keywords must be a list of non-empty strings")
