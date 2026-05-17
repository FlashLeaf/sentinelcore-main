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
        
        if use_ner:
            try:
                import spacy
                self.nlp = spacy.load("en_core_web_lg")
            except Exception:
                print("Warning: spaCy/NER not available. Falling back to regex-only PII detection.")
                self.use_ner = False
    
    def redact_pii(self, text: str, rules: Optional[Dict[str, bool]] = None) -> RedactionResult:
        """
        Redact PII from text based on rules.
        
        Args:
            text: Text to redact
            rules: Dictionary of PII types to redact (optional, uses DEFAULT_RULES if not provided)
            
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
                for match in matches:
                    original = match.group(0)
                    placeholder = self.REDACTION_PLACEHOLDERS.get(pii_type, "[REDACTED]")
                    redacted_text = redacted_text.replace(original, placeholder)
                    redactions.append({
                        "type": pii_type,
                        "original": original,
                        "redacted": placeholder
                    })
        
        # Apply NER-based redactions for person names
        if self.use_ner and self.nlp and rules.get("person_names", False):
            doc = self.nlp(redacted_text)
            for ent in doc.ents:
                if ent.label_ == "PERSON":
                    placeholder = self.REDACTION_PLACEHOLDERS["person"]
                    redacted_text = redacted_text.replace(ent.text, placeholder)
                    redactions.append({
                        "type": "person",
                        "original": ent.text,
                        "redacted": placeholder
                    })
        
        return RedactionResult(
            redacted_text=redacted_text,
            redactions=redactions
        )
    
    def scan_input(self, text: str) -> List[Dict[str, str]]:
        """
        Scan input text for PII (detection only, no redaction).
        Used to flag PII in user prompts before processing.
        
        Args:
            text: Input text to scan
            
        Returns:
            List of detected PII items with type and value
        """
        return self.detect_pii(text)
    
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
