"""PII detection and redaction using regex patterns and optional NER."""
import re
from dataclasses import dataclass, field

# Verhoeff check digit tables (dihedral group D5), used by Aadhaar numbers.
_VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_valid(number: str) -> bool:
    """True if the digits end in a valid Verhoeff check digit (spaces and hyphens ignored)."""
    digits = [int(c) for c in number if c.isdigit()]
    check = 0
    for i, digit in enumerate(reversed(digits)):
        check = _VERHOEFF_D[check][_VERHOEFF_P[i % 8][digit]]
    return bool(digits) and check == 0


@dataclass
class RedactionResult:
    """Result of PII redaction."""
    redacted_text: str
    redactions: list[dict[str, str]] = field(default_factory=list)


class PIIDetector:
    """PII detection and redaction using regex patterns and optional spaCy NER."""

    # Regex patterns for common PII. redact_pii applies them in this order, each to
    # the text the earlier ones left, so the Indian numbers go before "phone",
    # which would otherwise take a 10-digit account number. A pattern with a
    # group named "value" masks only that group (the account number, not the
    # word "account" before it).
    PATTERNS = {
        "ssn": r'\b\d{3}-\d{2}-\d{4}\b',
        "email": r'\b[\w\.-]+@[\w\.-]+\.\w{2,}\b',
        # Only a number written after an account word: bare long numbers are too common.
        "bank_account": r'(?i:\b(?:bank\s+)?(?:account|acct|a/c)(?:\s*(?:no\.?|number|num|#))?\s*[:#.-]?\s*)'
                        r'(?P<value>\d{9,18})\b',
        # 12 digits, first 2-9, optionally in groups of four; never part of a longer
        # number such as a card. The Verhoeff check in VALIDATORS rules out 9 in 10.
        "aadhaar": r'(?<![\d-])(?<!\d\s)[2-9]\d{3}([\s-]?)\d{4}\1\d{4}(?![\s-]?\d)',
        # Five letters, four digits, a letter; the 4th letter names the holder type.
        "pan": r'(?i:\b[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]\b)',
        # A letter (not Q, X or Z) and seven digits, the first and last not 0, written
        # after the word "passport": alone, that shape is too often an order or build number.
        "passport": r'(?i:\bpassport(?:\s+(?:no\.?|number|num|is))?\s*[:#.-]?\s*)'
                    r'(?P<value>[A-PR-WY][1-9]\d{5}[1-9])\b',
        # Bank code, a 0, then the branch code.
        "ifsc": r'\b[A-Z]{4}0[A-Z0-9]{6}\b',
        "phone": r'\b(?:\+?1[-.]?)?\(?\d{3}\)?[-.]?\d{3}[-.]?\d{4}\b',
        "credit_card": r'\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b',
        "ip_address": r'\b(?:\d{1,3}\.){3}\d{1,3}\b'
    }

    # Redaction placeholders
    REDACTION_PLACEHOLDERS = {
        "ssn": "[SSN]",
        "email": "[EMAIL]",
        "phone": "[PHONE]",
        "credit_card": "[CREDIT_CARD]",
        "ip_address": "[IP_ADDRESS]",
        "person": "[NAME]",
        "aadhaar": "[AADHAAR]",
        "pan": "[PAN]",
        "passport": "[PASSPORT]",
        "bank_account": "[BANK_ACCOUNT]",
        "ifsc": "[IFSC]"
    }

    # Extra checks a match must pass, beyond its pattern
    VALIDATORS = {
        "aadhaar": verhoeff_valid,
    }

    # Default redaction rules (all types enabled)
    DEFAULT_RULES = {
        "ssn": True,
        "email": True,
        "phone": True,
        "credit_card": True,
        "ip_address": True,
        "person_names": True,
        "aadhaar": True,
        "pan": True,
        "passport": True,
        "bank_account": True,
        "ifsc": True
    }

    def __init__(self, use_ner: bool = True):
        """
        Initialize PII detector.

        Args:
            use_ner: Whether to use spaCy NER (requires model download)
        """
        self.use_ner = use_ner
        self.nlp = None

        try:
            from faker import Faker
            self.faker = Faker()
            # Seed the faker randomly for true stateless substitution
            import random
            self.faker.seed_instance(random.randint(0, 100000))
        except ImportError:
            self.faker = None
            print("Warning: Faker not installed. Using static placeholders.")

        if use_ner:
            try:
                import spacy
                self.nlp = spacy.load("en_core_web_lg")
            except Exception:
                print("Warning: spaCy/NER not available. Falling back to regex-only PII detection.")
                self.use_ner = False

    def redact_pii(
        self,
        text: str,
        rules: dict[str, bool] | None = None,
        synthetic: bool = True
    ) -> RedactionResult:
        """
        Redact PII from text based on rules.

        Redaction records name the type and the replacement, never the
        original value: returning or storing it would undo the redaction.

        Args:
            text: Text to redact
            rules: Dictionary of PII types to redact (optional, uses DEFAULT_RULES if not provided)
            synthetic: Replace with realistic fake values (True) or fixed
                placeholders such as [EMAIL] (False)

        Returns:
            RedactionResult with redacted text and details
        """
        if rules is None:
            rules = self.DEFAULT_RULES

        redacted_text = text
        redactions = []

        # Apply regex-based redactions
        for pii_type, pattern in self.PATTERNS.items():
            if rules.get(pii_type, False):
                matches = self._matches(pii_type, pattern, redacted_text)
                # Process matches in reverse so indices don't shift when replacing
                for match in reversed(matches):
                    placeholder = self._replacement(pii_type, synthetic)

                    # Replace just this specific match occurrence to handle multiple distinct matches
                    start, end = self._span(match)
                    redacted_text = redacted_text[:start] + placeholder + redacted_text[end:]

                    redactions.append({
                        "type": pii_type,
                        "redacted": placeholder
                    })

        # Apply NER-based redactions for person names
        if self.use_ner and self.nlp and rules.get("person_names", False):
            doc = self.nlp(redacted_text)
            # Process in reverse to maintain character indices
            for ent in reversed(doc.ents):
                if ent.label_ == "PERSON":
                    placeholder = self._replacement("person", synthetic)
                    start, end = ent.start_char, ent.end_char
                    redacted_text = redacted_text[:start] + placeholder + redacted_text[end:]
                    redactions.append({
                        "type": "person",
                        "redacted": placeholder
                    })

        return RedactionResult(
            redacted_text=redacted_text,
            redactions=redactions
        )

    def redact_for_storage(self, text: str | None) -> str | None:
        """Redact every PII type with fixed placeholders, for logs and
        anything else persisted outside the encrypted memory store."""
        if not text:
            return text
        return self.redact_pii(text, self.DEFAULT_RULES, synthetic=False).redacted_text

    def _matches(self, pii_type: str, pattern: str, text: str) -> list[re.Match]:
        valid = self.VALIDATORS.get(pii_type)
        matches = re.finditer(pattern, text)
        return [m for m in matches if valid is None or valid(text[slice(*self._span(m))])]

    @staticmethod
    def _span(match: re.Match) -> tuple[int, int]:
        """The part to mask: the "value" group if the pattern has one, else the whole match."""
        return match.span("value") if "value" in match.re.groupindex else match.span()

    def _replacement(self, pii_type: str, synthetic: bool) -> str:
        if synthetic:
            return self._get_synthetic_data(pii_type)
        return self.REDACTION_PLACEHOLDERS.get(pii_type, "[REDACTED]")

    def _get_synthetic_data(self, pii_type: str) -> str:
        """Generate synthetic data using Faker, or fallback to placeholder."""
        if not self.faker:
            return self.REDACTION_PLACEHOLDERS.get(pii_type, "[REDACTED]")

        if pii_type == "ssn":
            return self.faker.ssn()
        elif pii_type == "email":
            return self.faker.email()
        elif pii_type == "phone":
            # Just basic format to avoid breaking regexes in tests
            return f"{self.faker.random_int(100,999)}-{self.faker.random_int(100,999)}-{self.faker.random_int(1000,9999)}"
        elif pii_type == "credit_card":
            return self.faker.credit_card_number()
        elif pii_type == "ip_address":
            return self.faker.ipv4()
        elif pii_type == "person":
            return self.faker.name()

        return self.REDACTION_PLACEHOLDERS.get(pii_type, "[REDACTED]")

    def scan_input(self, text: str) -> list[dict[str, str]]:
        """
        Scan input text for PII (detection only, no redaction).
        Used to flag PII in user prompts before processing.

        Args:
            text: Input text to scan

        Returns:
            Detected PII items with type and position. The values are left
            out because this result is returned to clients and logged.
        """
        return [
            {"type": item["type"], "start": item["start"], "end": item["end"]}
            for item in self.detect_pii(text)
        ]

    def detect_pii(self, text: str) -> list[dict[str, str]]:
        """
        Detect PII without redacting.

        Args:
            text: Text to analyze

        Returns:
            List of detected PII items
        """
        detected = []

        for pii_type, pattern in self.PATTERNS.items():
            for match in self._matches(pii_type, pattern, text):
                start, end = self._span(match)
                detected.append({
                    "type": pii_type,
                    "value": text[start:end],
                    "start": start,
                    "end": end
                })

        # NER-based detection
        if self.use_ner and self.nlp:
            doc = self.nlp(text)
            for ent in doc.ents:
                if ent.label_ in ["PERSON", "ORG", "GPE"]:
                    detected.append({
                        "type": ent.label_.lower(),
                        "value": ent.text,
                        "start": ent.start_char,
                        "end": ent.end_char
                    })

        return detected


# Global instance (uses regex-only by default; NER activates if spaCy model is available)
pii_detector = PIIDetector(use_ner=True)
