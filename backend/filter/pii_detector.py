"""PII detection and redaction using regex patterns and optional NER."""
import re
from typing import List, Dict, Optional
from dataclasses import dataclass, field


@dataclass
class RedactionResult:
    """Result of PII redaction."""
    redacted_text: str
    redactions: List[Dict[str, str]] = field(default_factory=list)
    

class PIIDetector:
    """PII detection and redaction using regex patterns and optional spaCy NER."""
    
    # Regex patterns for common PII
    PATTERNS = {
        "ssn": r'\b\d{3}-\d{2}-\d{4}\b',
        "email": r'\b[\w\.-]+@[\w\.-]+\.\w{2,}\b',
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
        "person": "[NAME]"
    }
    
    # Default redaction rules (all types enabled)
    DEFAULT_RULES = {
        "ssn": True,
        "email": True,
        "phone": True,
        "credit_card": True,
        "ip_address": True,
        "person_names": True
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
        rules: Optional[Dict[str, bool]] = None,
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
                matches = list(re.finditer(pattern, redacted_text))
                # Process matches in reverse so indices don't shift when replacing
                for match in reversed(matches):
                    placeholder = self._replacement(pii_type, synthetic)
                    
                    # Replace just this specific match occurrence to handle multiple distinct matches
                    start, end = match.span()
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

    def redact_for_storage(self, text: Optional[str]) -> Optional[str]:
        """Redact every PII type with fixed placeholders, for logs and
        anything else persisted outside the encrypted memory store."""
        if not text:
            return text
        return self.redact_pii(text, self.DEFAULT_RULES, synthetic=False).redacted_text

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
    
    def scan_input(self, text: str) -> List[Dict[str, str]]:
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
    
    def detect_pii(self, text: str) -> List[Dict[str, str]]:
        """
        Detect PII without redacting.
        
        Args:
            text: Text to analyze
            
        Returns:
            List of detected PII items
        """
        detected = []
        
        for pii_type, pattern in self.PATTERNS.items():
            matches = re.finditer(pattern, text)
            for match in matches:
                detected.append({
                    "type": pii_type,
                    "value": match.group(0),
                    "start": match.start(),
                    "end": match.end()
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
