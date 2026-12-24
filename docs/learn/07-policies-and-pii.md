# 7. Policies and PII

## Why it matters here

A gateway is only as good as its rules. Today SentinelCore's rules are named
**policies**: each one says which words are blocked, which kinds of personal data
are masked, and how long memories are kept. This chapter shows how they work, where
they are weak, and why Phase 2 replaces the weakest part.

## The idea

### Policy as data

The rules live in a file, `backend/policy/rules.json`, not in the code. An admin can
change them without a new release, and the file can be reviewed like any other
change. There are three policies:

| Policy | Memories kept | Masked | Blocked words |
|---|---|---|---|
| `default` | 24 hours | email, SSN, phone, card, names | password, social security |
| `strict` | 1 hour | all of those, plus IP addresses | also credit card, bank account, secret key |
| `open` | 7 days | SSN and card only | password |

Every request names a policy with `policy_tag`. Two rules keep this safe:

- **Fail closed.** An unknown policy name is an error (400), not a silent fall-back
  to `default`. If an admin mistypes `strcit`, the request fails loudly instead of
  being handled more loosely than intended.
- **Validate before saving.** A new rules file is checked completely before it
  replaces the old one: no unknown fields, no missing fields, a `default` policy,
  a TTL from 1 hour to 1 year. A typo cannot switch protection off.

### PII and how to find it

**PII** (personally identifiable information) is data that points to a person:
names, emails, phone numbers, ID numbers, card numbers. There are three ways to
find it:

| Method | Good for | Weak at |
|---|---|---|
| Regular expressions | Fixed formats: emails, card numbers | Anything without a fixed format; formats from other countries |
| Checksums (for example Luhn) | Cutting false alarms on card numbers | Only works where a checksum exists |
| Named entity recognition (NER) | Names, places, organisations | Slow, needs a large model, makes mistakes |

Any detector makes two kinds of mistakes. A **false positive** masks something
harmless; a **false negative** lets real PII through. For a privacy control, false
negatives are worse, but too many false positives make people turn it off.

### Masking styles

| Style | Example | Use |
|---|---|---|
| Placeholder | `[EMAIL]` | Logs: clear that something was removed |
| Synthetic value | `rachael19@example.net` | Text people read: still looks natural |
| Token (reversible) | `EMAIL_7f3a` + a vault | When the original must be restored later |

SentinelCore uses synthetic values in answers and placeholders in the audit log. It
does not use reversible tokens.

### Keeping less, for less time

The safest data is data you no longer have. Each policy sets a **TTL** (time to
live); expired memories are deleted. Users can also ask to delete everything about
them ("forget me"), which privacy laws require: the GDPR (Article 17) and India's
Digital Personal Data Protection Act, 2023 both give people a right to erasure.

### Why keyword blocking is weak

Blocking prompts that contain certain words is easy to build and easy to beat:

- **Bypasses:** `pass word`, `creditcard`, `p@ssword`, another language, base64.
- **False alarms:** "How do I reset my password?" is blocked under every policy.

It also looks at the wrong thing. The danger in an AI agent is not a word in the
user's prompt but data going somewhere it should not. Phase 2 replaces keyword
blocking with labels on data and rules on where it may go (chapter 11).

## In the code

**Loading and checking policies** (`backend/policy/engine.py`):

```python
_SEPARATORS = re.compile(r"[\s_\-]+")

def _normalise(text: str) -> str:
    return _SEPARATORS.sub(" ", text.lower()).strip()
```

`is_allowed` normalises both the prompt and each keyword, then checks for a
substring. The code says what it cannot do:

```python
# Plain substring matching: easy to bypass with synonyms or encodings.
# Phase 2 replaces keyword blocking with data-flow labels and egress policy.
```

`require_known_policy` raises `UnknownPolicyError` for unknown names, which the API
turns into 400. `backend/policy/schema.py` has `validate_rules`, used by the
admin-only `PUT /policies`.

**Retention** (`backend/api/memory.py`): `resolve_ttl` takes the TTL from the
policy, and allows a client to ask only for a shorter one. Expired memories are
deleted when a user's memories are read, at startup, and every 10 minutes
(`backend/memory/cleanup.py`, `memory_cleanup_interval_minutes`).

**Finding PII** (`backend/filter/pii_detector.py`):

```python
PATTERNS = {
    "ssn": r'\b\d{3}-\d{2}-\d{4}\b',
    "email": r'\b[\w\.-]+@[\w\.-]+\.\w{2,}\b',
    "phone": r'\b(?:\+?1[-.]?)?\(?\d{3}\)?[-.]?\d{3}[-.]?\d{4}\b',
    "credit_card": r'\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b',
    "ip_address": r'\b(?:\d{1,3}\.){3}\d{1,3}\b'
}
```

That is the shape of the US patterns. Indian numbers come next in the same dict,
before `phone`, because each pattern runs on the text the earlier ones left:

| Type | Matches | Extra check |
|---|---|---|
| `aadhaar` | 12 digits, first 2-9, optionally `1234 5678 9012` | Verhoeff check digit (`verhoeff_valid`), and never part of a longer number |
| `pan` | `ABCPE1234F`: 5 letters, 4 digits, a letter | 4th letter must be a holder type (P person, C company, ...) |
| `passport` | A letter (not Q, X, Z) and 7 digits **after** "passport" | only the number is masked, the word stays |
| `bank_account` | 9-18 digits **after** "account", "acct" or "a/c" | only the number is masked, the word stays |
| `ifsc` | `ABCD0123456`: 4 letters, a 0, 6 letters or digits | none |

A check digit is a digit computed from the others, so a typo or a random number
usually fails it. Verhoeff catches every single-digit error and every swap of two
neighbouring digits; about 1 random 12-digit number in 10 still passes.

Names are found with spaCy's `en_core_web_lg` model **only if it is installed**.
Without it, the server prints a warning and `person_names: true` masks nothing.

- `redact_pii` replaces matches from the end of the text backwards, so earlier
  positions do not shift. Its records name the type and the replacement, never
  the original value.
- `redact_for_storage` masks every type with placeholders. Anything written
  outside the encrypted store (the audit log) goes through it.
- `scan_input` reports the types and positions of PII in a prompt, never the values.

**What happens to PII in `POST /infer`:**

| Data | What is done to it |
|---|---|
| The user's prompt | Scanned, then masked with placeholders by the policy's rules **before it is sent to the model** |
| Recent memories (the context) | Decrypted, then masked the same way before they are sent |
| The model's answer | Masked by the policy's rules before anyone sees it |
| The new memory | The prompt as typed plus the masked answer, encrypted |
| The audit log | Prompt and answer masked with placeholders |

## Try it

Run from the repository root (it needs the `.env` from chapter 2):

```bash
python - <<'EOF'
from backend.filter.pii_detector import PIIDetector
from backend.policy.engine import policy_engine

d = PIIDetector(use_ner=False)
text = ("Mail priya@example.com or call 415-555-0134. Card 4111 1111 1111 1111. "
        "Mobile +91 98765 43210, PAN ABCDE1234F.")
print(d.redact_pii(text, synthetic=False).redacted_text)
print(d.redact_pii(text).redacted_text)

for p in ["How do I reset my password?", "what is my pass word", "my Credit_Card number", "creditcard"]:
    print(repr(p), policy_engine.is_allowed(p, "strict"))
EOF
```

You will see the email, US phone and card masked, while the Indian mobile number
and the PAN pass straight through. You will also see one false alarm and two
bypasses in four lines.

## What went wrong, and the fix

1. **Unknown policies became `default`.** A typo meant weaker protection with no
   warning. Fix: `require_known_policy` and a 400.
2. **Any dashboard user could change the rules.** The Streamlit policy editor
   wrote `rules.json` straight to disk, with no check and no record, so a typo
   could quietly switch protection off. Fix: `PUT /policies` is admin-only, runs
   `validate_rules` first, writes the file atomically and adds an audit entry with
   hashes of the old and new rules. Rules are also validated at startup.
3. **Expired data was kept and could still be read.** Memories past their TTL
   were never deleted, and an `include_expired` option returned them. Fix: they are
   deleted on read, at startup and on a schedule, and the option is gone.
4. **`credit-card` did not match `credit card`.** Fix: `_normalise`. Lesson: a
   blocklist fix only moves the bypass (`creditcard` still passes).
5. **The redaction kept what it removed.** Redaction records stored the original
   value, `scan_input` returned the values, and the audit log held raw prompts.
   Fix: none of them keep values any more, with tests that the audit log holds no
   raw PII.
6. **The policies depended on where the server was started.** `POLICY_RULES_PATH`
   was read from the current folder, and a missing file quietly fell back to one
   built-in policy. Started anywhere but the repository root, `strict` and `open`
   vanished, and an admin's `PUT /policies` then wrote `rules.json` into the wrong
   folder. Fix: a relative path is read from the repository root, and a missing
   file stops start-up with its path in the message (`tests/test_policy_path.py`).
   Lesson: a silent fallback hides a misconfiguration until it costs you.

## Known gaps

1. **Masking stops only what the patterns find.** A number the patterns miss (see
   2) still reaches the model provider. The model also sees `[AADHAAR]`, not the
   number, so a task that needs the real value fails; restoring values in the
   answer is Phase 2 work. And only traffic through `/infer` is masked: someone
   pasting into an AI tool in a browser never passes SentinelCore.
2. **Patterns guess.** Indian phone numbers written `+91 98765 43210`, and IBANs, are
   not found, and cards have no Luhn check. Bank account and passport numbers are
   found only after the word ("account", "passport"), so one written alone is
   missed. 1 in 10 random 12-digit numbers is masked as an Aadhaar.
3. **Names need a large optional model.** Without it, name masking is silently off.
4. **Keyword blocking** is easy to bypass and blocks harmless questions.

## Build it yourself

Write an Indian PII detector for your notes API. Tests first:

```python
import pytest
from pii import find_pii

@pytest.mark.parametrize("text,kind", [
    ("PAN ABCDE1234F", "pan"),
    ("call +91 98765 43210", "in_mobile"),
    ("call 9876543210", "in_mobile"),
    ("card 4111 1111 1111 1111", "card"),
])
def test_finds(text, kind):
    assert kind in {f["type"] for f in find_pii(text)}

def test_card_needs_a_valid_luhn_checksum():
    assert find_pii("order 1234 5678 9012 3456") == []

def test_values_are_never_returned():
    assert all("value" not in f for f in find_pii("PAN ABCDE1234F"))
```

Then:

1. Write the patterns. PAN is five letters, four digits, one letter; Indian mobile
   numbers start with 6 to 9 and have ten digits.
2. Add the [Luhn check](https://en.wikipedia.org/wiki/Luhn_algorithm) for cards.
3. Add a policy file with `ttl_hours` and a list of types to mask, and a validator
   that rejects unknown fields. Write the test for an unknown policy name first.
4. Stretch: compare your detector with [Microsoft Presidio](https://microsoft.github.io/presidio/)
   on the same sentences.

## Check yourself

1. Why is an unknown policy name an error instead of falling back to `default`?
2. Give one false positive and one false negative of the `phone` pattern.
3. Why does the audit log use `[EMAIL]` rather than a synthetic email?
4. A user writes "my Aadhaar is 1234 5678 9012" with the `strict` policy. Follow it
   through `POST /infer`: where does that number end up?
5. Why is keyword blocking the wrong tool for stopping data leaks from an agent?

## Go deeper

- [OWASP Top 10 for LLM Applications 2025: LLM02 Sensitive Information Disclosure](https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/)
- [NIST SP 800-122: Guide to Protecting the Confidentiality of PII](https://csrc.nist.gov/pubs/sp/800/122/final)
- [spaCy: named entities](https://spacy.io/usage/linguistic-features#named-entities)
- [Microsoft Presidio](https://microsoft.github.io/presidio/)
- [GDPR Article 17: right to erasure](https://gdpr-info.eu/art-17-gdpr/)

Next: [8. Audit logs](08-audit-logs.md)
