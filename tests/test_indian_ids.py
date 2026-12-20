"""Indian identity and bank numbers are found and masked like the US ones.

Every value here is made up. The Aadhaar numbers are built to pass (or fail)
the Verhoeff check digit, which is what separates them from any 12 digits.
"""
from pathlib import Path

import pytest

from backend.filter.pii_detector import PIIDetector, verhoeff_valid

AADHAAR = "234567890124"  # made up; its last digit is a valid Verhoeff check digit


@pytest.fixture(scope="module")
def detector():
    return PIIDetector(use_ner=False)


def types_in(detector, text):
    return [item["type"] for item in detector.detect_pii(text)]


def test_the_made_up_aadhaar_has_a_valid_check_digit():
    assert verhoeff_valid(AADHAAR)
    assert not verhoeff_valid(AADHAAR[:-1] + str((int(AADHAAR[-1]) + 1) % 10))


@pytest.mark.parametrize("text, expected", [
    (f"My Aadhaar is {AADHAAR}", "aadhaar"),
    (f"Aadhaar: {AADHAAR[:4]} {AADHAAR[4:8]} {AADHAAR[8:]}", "aadhaar"),
    (f"UID {AADHAAR[:4]}-{AADHAAR[4:8]}-{AADHAAR[8:]}", "aadhaar"),
    ("PAN ABCPE1234F", "pan"),
    ("pan: abcpe1234f", "pan"),
    ("passport no. K1234567", "passport"),
    ("Passport number: K1234567", "passport"),
    ("my passport is K1234567", "passport"),
    ("IFSC ABCD0123456", "ifsc"),
    ("bank account number 12345678901", "bank_account"),
    ("A/c no: 001234567890123", "bank_account"),
    ("acct #9876543210987", "bank_account"),
])
def test_indian_ids_are_found(detector, text, expected):
    assert expected in types_in(detector, text)


@pytest.mark.parametrize("text, not_expected", [
    # 12 digits with a wrong check digit, or starting with 0 or 1, are not Aadhaar
    (f"order {AADHAAR[:-1]}{(int(AADHAAR[-1]) + 1) % 10}", "aadhaar"),
    ("ref 123456789012", "aadhaar"),
    # 12 digits inside a 16-digit card number are not an Aadhaar
    (f"card {AADHAAR}1234", "aadhaar"),
    (f"card {AADHAAR[:4]} {AADHAAR[4:8]} {AADHAAR[8:]} 1234", "aadhaar"),
    # the 4th letter of a PAN names the holder type; D is not one
    ("code ABCDE1234F", "pan"),
    # the 5th character of an IFSC is always 0
    ("code ABCD1123456", "ifsc"),
    # a long number with no account word before it is not called an account
    ("tracking 123456789012345", "bank_account"),
    # a letter and seven digits are a passport only after the word "passport"
    ("Order A1234567 shipped", "passport"),
    ("Version B2023041 build", "passport"),
])
def test_lookalikes_are_not_flagged(detector, text, not_expected):
    assert not_expected not in types_in(detector, text)


def test_storage_masks_indian_ids_and_keeps_the_account_word(detector):
    text = (f"Aadhaar {AADHAAR}, PAN ABCPE1234F, passport K1234567, "
            "account number 12345678901 at IFSC ABCD0123456")
    masked = detector.redact_for_storage(text)
    for value in (AADHAAR, "ABCPE1234F", "K1234567", "12345678901", "ABCD0123456"):
        assert value not in masked
    assert "account number [BANK_ACCOUNT]" in masked
    assert "[AADHAAR]" in masked and "[PAN]" in masked and "[PASSPORT]" in masked and "[IFSC]" in masked


def test_shipped_policies_mask_indian_ids():
    """The shipped policies turn the new types on, and the policy schema accepts them."""
    from backend.policy.engine import PolicyEngine
    from backend.policy.schema import PII_TYPES

    engine = PolicyEngine(str(Path(__file__).parent.parent / "backend" / "policy" / "rules.json"))
    for name in ("default", "strict", "open"):
        rules = engine.get_redaction_rules(name)
        for pii_type in ("aadhaar", "pan", "passport", "bank_account"):
            assert rules.get(pii_type) is True, (name, pii_type)
    assert {"aadhaar", "pan", "passport", "bank_account", "ifsc"} <= PII_TYPES
