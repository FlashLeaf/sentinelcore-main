"""Policy enforcement engine with per-policy-tag support."""
import json
import os
import re
import sys
from pathlib import Path

import yaml

from backend.config import settings
from backend.env_file import REPO_ROOT
from backend.policy.schema import validate_rules

_SEPARATORS = re.compile(r"[\s_\-]+")


def _normalise(text: str) -> str:
    """Lower-case, with any run of spaces, underscores or hyphens as one space,
    so "Credit_Card", "credit-card" and "credit   card" all read "credit card"."""
    return _SEPARATORS.sub(" ", text.lower()).strip()


class UnknownPolicyError(KeyError):
    """A policy tag that is not in the rules."""


class PolicyEngine:
    """Policy enforcement engine supporting multiple named policies.

    Each policy defines its own TTL, redaction rules, and blocked keywords,
    enabling fine-grained governance (e.g., 'strict' for financial data,
    'open' for casual chat).
    """

    DEFAULT_POLICY = {
        "ttl_hours": 24,
        "redaction_rules": {
            "email": True,
            "ssn": True,
            "phone": True,
            "credit_card": True,
            "person_names": True,
            "ip_address": False,
            "aadhaar": True,
            "pan": True,
            "passport": True,
            "bank_account": True,
            "ifsc": True
        },
        "blocked_keywords": ["password", "social security"]
    }

    def __init__(self, rules_path: str | None = None):
        """
        Initialize policy engine with rules.

        Args:
            rules_path: Path to policy rules JSON/YAML file (optional). A relative
                path is read from the repository root, not the current folder.
                Without one, the built-in default policy is used.
        """
        path = Path(rules_path) if rules_path else None
        if path is not None and not path.is_absolute():
            path = Path(REPO_ROOT) / path
        self.rules_path = path
        self.rules = self._load_rules()

    def _load_rules(self) -> dict:
        """Load policy rules from JSON or YAML file."""
        if self.rules_path is None:
            return {
                "version": "2.0",
                "policies": {
                    "default": self.DEFAULT_POLICY.copy()
                }
            }

        if not self.rules_path.exists():
            # Never fall back to the built-in policy: the named policies would vanish
            # silently, and a later PUT /policies would write the file elsewhere.
            raise FileNotFoundError(
                f"Policy rules file not found: {self.rules_path}. "
                "Set POLICY_RULES_PATH to an existing rules file."
            )
        with open(self.rules_path) as f:
            content = f.read()

        # Support both JSON and YAML
        if self.rules_path.suffix in ('.yaml', '.yml'):
            rules = yaml.safe_load(content)
        else:
            rules = json.loads(content)

        # Handle v1 schema (flat rules without "policies" key)
        if "policies" not in rules:
            rules = {
                "version": "2.0",
                "policies": {
                    "default": {
                        "ttl_hours": rules.get("default_ttl_hours", 24),
                        "redaction_rules": rules.get("redaction_rules", {}),
                        "blocked_keywords": rules.get("blocked_keywords", [])
                    }
                }
            }

        validate_rules(rules)
        return rules

    def reload_rules(self):
        """Reload rules from file (for dynamic updates)."""
        self.rules = self._load_rules()

    def _get_policy(self, policy_tag: str = "default") -> dict:
        """Get a policy by tag. An unknown tag is an error, never a silent
        fallback to 'default': a typo must not weaken the policy applied."""
        policies = self.rules.get("policies", {})
        if policy_tag not in policies:
            raise UnknownPolicyError(policy_tag)
        return policies[policy_tag]

    def require_policy(self, policy_tag: str) -> None:
        """Raise UnknownPolicyError if the tag is not a defined policy."""
        self._get_policy(policy_tag)

    def get_available_policies(self) -> list[str]:
        """Return list of available policy tag names."""
        return list(self.rules.get("policies", {}).keys())

    def is_allowed(self, prompt: str, policy_tag: str = "default") -> tuple:
        """
        Check if prompt is allowed by policy.

        Args:
            prompt: User prompt to check
            policy_tag: Which policy to enforce

        Returns:
            Tuple of (is_allowed, violation_reason)
        """
        policy = self._get_policy(policy_tag)
        # Plain substring matching: easy to bypass with synonyms or encodings.
        # Phase 2 replaces keyword blocking with data-flow labels and egress policy.
        prompt_normalised = _normalise(prompt)

        blocked_keywords = policy.get("blocked_keywords", [])
        for keyword in blocked_keywords:
            if _normalise(keyword) in prompt_normalised:
                return False, f"Blocked keyword detected: '{_normalise(keyword)}' (policy: {policy_tag})"

        return True, None

    def get_ttl(self, policy_tag: str = "default") -> int:
        """
        Get TTL for a specific policy tag.

        Args:
            policy_tag: Policy identifier

        Returns:
            TTL in hours
        """
        policy = self._get_policy(policy_tag)
        return policy.get("ttl_hours", 24)

    def get_redaction_rules(self, policy_tag: str = "default") -> dict[str, bool]:
        """Get active redaction rules for a specific policy tag."""
        policy = self._get_policy(policy_tag)
        return policy.get("redaction_rules", {})

    def should_redact(self, pii_type: str, policy_tag: str = "default") -> bool:
        """
        Check if a PII type should be redacted under a given policy.

        Args:
            pii_type: Type of PII (email, ssn, phone, etc.)
            policy_tag: Policy to check against

        Returns:
            True if should redact
        """
        rules = self.get_redaction_rules(policy_tag)
        return rules.get(pii_type, False)

    def get_policy_summary(self, policy_tag: str = "default") -> dict:
        """Get a human-readable summary of a policy for audit logs."""
        policy = self._get_policy(policy_tag)
        return {
            "policy_tag": policy_tag,
            "ttl_hours": policy.get("ttl_hours", 24),
            "redaction_types_enabled": [
                k for k, v in policy.get("redaction_rules", {}).items() if v
            ],
            "blocked_keyword_count": len(policy.get("blocked_keywords", []))
        }

    def save_rules(self, rules: dict, path: str | None = None):
        """Validate rules, write them atomically, and start using them.

        Raises InvalidRulesError (and changes nothing) if the rules are invalid.
        """
        validate_rules(rules)
        target = Path(path) if path else self.rules_path
        if not target:
            raise ValueError("No rules path specified")

        tmp = target.with_name(target.name + ".tmp")
        with open(tmp, 'w') as f:
            if target.suffix in ('.yaml', '.yml'):
                yaml.safe_dump(rules, f, default_flow_style=False)
            else:
                json.dump(rules, f, indent=2)
            f.write("\n")
        os.replace(tmp, target)
        self.rules = rules


# Global instance

try:
    policy_engine = PolicyEngine(settings.policy_rules_path)
except FileNotFoundError as e:
    sys.exit(f"SentinelCore cannot start: {e}")


def require_known_policy(policy_tag: str) -> None:
    """For API handlers: a 400 naming the valid policies if the tag is unknown."""
    from fastapi import HTTPException
    try:
        policy_engine.require_policy(policy_tag)
    except UnknownPolicyError:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown policy_tag '{policy_tag}'. "
                   f"Available: {', '.join(policy_engine.get_available_policies())}",
        ) from None
