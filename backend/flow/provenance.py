"""Where each argument of a tool call came from (Phase 2, step 2).

The context label (labels.py) says a tool call was untrusted-influenced. That alone
would block every action after any tool result. Provenance is the precise part:
for each argument value, which messages contain it? If the user (or a trusted
tool) supplied the value, an untrusted context did not choose it. CaMeL's
send_email policy asks the same question of the recipients.

Rules, each a security decision:
- Sources are system, developer, user and tool messages. The model's own earlier
  output is not a source: it could repeat an attacker's value and so launder it.
- A value counts as TRUSTED if any trusted source contains it, UNTRUSTED if only
  untrusted sources do, and UNKNOWN if none does (the model made or composed it).
- Matching ignores case and runs of whitespace, and needs whole tokens: "13" is
  not found inside "2013". A short value can still occur in trusted text by
  chance; the egress policy decides which arguments are worth that risk.
- true, false and null carry no provenance and are skipped. Numbers are traced as
  the text they would appear as.
"""
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass

from backend.flow.labels import TRUSTED, UNTRUSTED, label_messages, message_text

UNKNOWN = "unknown"
_SOURCE_ROLES = {"system", "developer", "user", "tool"}
_SPACES = re.compile(r"\s+")


@dataclass(frozen=True)
class ArgumentOrigin:
    path: str               # "recipients[0]", "recipient.iban", or "" for the whole arguments
    value: str
    integrity: str          # TRUSTED, UNTRUSTED or UNKNOWN
    sources: frozenset[str]


def _normalise(text: str) -> str:
    return _SPACES.sub(" ", text).strip().casefold()


def _leaves(value, path: str = ""):
    """(path, text) for every traceable value in the arguments."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _leaves(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from _leaves(item, f"{path}[{i}]")
    elif isinstance(value, bool) or value is None:
        return
    elif isinstance(value, float) and value.is_integer():
        yield path, str(int(value))
    elif isinstance(value, (int, float)):
        yield path, str(value)
    elif isinstance(value, str) and value.strip():
        yield path, value


def _pattern(value: str) -> re.Pattern:
    """`value` as a whole token: no letter or digit directly before or after it."""
    start = r"(?<![^\W_])" if re.match(r"\w", value[0]) else ""
    end = r"(?![^\W_])" if re.match(r"\w", value[-1]) else ""
    return re.compile(start + re.escape(value) + end)


def trace_tool_call(
    messages: list[dict],
    name: str,
    arguments,
    trusted_tools: Iterable[str] = (),
    private_tools: Iterable[str] = (),
) -> list[ArgumentOrigin]:
    """The origin of every argument value of a call to tool `name`. `arguments` is
    the call's arguments: a dict, or the JSON string OpenAI sends."""
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except ValueError:
            pass                       # not JSON: trace the whole string as one value

    labels = label_messages(messages, trusted_tools, private_tools)
    sources = [(_normalise(message_text(m.get("content"))), label)
               for m, label in zip(messages, labels, strict=True) if m.get("role") in _SOURCE_ROLES]

    origins = []
    for path, raw in _leaves(arguments):
        pattern = _pattern(_normalise(raw))
        found = [label for text, label in sources if pattern.search(text)]
        if any(label.integrity == TRUSTED for label in found):
            integrity, found = TRUSTED, [lab for lab in found if lab.integrity == TRUSTED]
        elif found:
            integrity = UNTRUSTED
        else:
            integrity = UNKNOWN
        origins.append(ArgumentOrigin(path, raw, integrity, frozenset().union(*(lab.sources for lab in found))))
    return origins
