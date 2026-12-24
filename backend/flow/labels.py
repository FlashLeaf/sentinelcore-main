"""Data-flow labels for an OpenAI-format conversation (chapter 11).

Every message gets a label:

- integrity: TRUSTED for what the operator or the user wrote (system, developer,
  user messages); UNTRUSTED for a tool result, unless the policy names that tool
  as trusted. Anyone who can put text where a tool reads it (an email, a web page,
  a calendar entry) can write into a tool result.
- confidentiality: PRIVATE if the text holds personal data the PII detector finds,
  or comes from a tool the policy names as private; otherwise PUBLIC.
- sources: where the content came from ("system", "user", "tool:<name>").

Labels join as data flows: integrity takes the lowest, confidentiality the
highest. A model's output carries the join of everything it had read, because the
gateway cannot see which part of the context the model used. So once an untrusted
tool result is in the conversation, everything the model writes afterwards is
untrusted-influenced. That is coarse on purpose; Phase 2 measures what it costs.
"""
from collections.abc import Iterable
from dataclasses import dataclass

from backend.filter.pii_detector import pii_detector

TRUSTED, UNTRUSTED = "trusted", "untrusted"
PUBLIC, PRIVATE = "public", "private"

# Roles whose text is the operator's or the user's own.
_TRUSTED_ROLES = {"system": "system", "developer": "system", "user": "user"}
# What the PII detector finds that counts as personal data. Its NER can also tag
# organisations and places, which are not personal data on their own.
_PERSONAL_TYPES = set(pii_detector.PATTERNS) | {"person"}


@dataclass(frozen=True)
class Label:
    integrity: str
    confidentiality: str
    sources: frozenset[str]


def join(*labels: Label) -> Label:
    """The label of data made from all of `labels`: untrusted if any part is,
    private if any part is. Joining nothing gives the bottom label."""
    return Label(
        integrity=UNTRUSTED if any(lab.integrity == UNTRUSTED for lab in labels) else TRUSTED,
        confidentiality=PRIVATE if any(lab.confidentiality == PRIVATE for lab in labels) else PUBLIC,
        sources=frozenset().union(*(lab.sources for lab in labels)),
    )


def message_text(content) -> str:
    """The text of a message's content: a string, or a list of text parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


def _has_personal_data(text: str) -> bool:
    return any(item["type"] in _PERSONAL_TYPES for item in pii_detector.detect_pii(text)) if text else False


def label_messages(
    messages: list[dict],
    trusted_tools: Iterable[str] = (),
    private_tools: Iterable[str] = (),
) -> list[Label]:
    """One label per message, in order."""
    trusted_tools, private_tools = set(trusted_tools), set(private_tools)
    call_names: dict[str, str] = {}   # tool_call_id -> tool name, from the assistant's calls
    labels: list[Label] = []

    for message in messages:
        role = message.get("role")
        text = message_text(message.get("content"))
        private = _has_personal_data(text)

        if role in _TRUSTED_ROLES:
            label = Label(TRUSTED, PRIVATE if private else PUBLIC, frozenset({_TRUSTED_ROLES[role]}))
        elif role == "tool":
            name = call_names.get(message.get("tool_call_id"), message.get("name") or "unknown")
            label = Label(
                TRUSTED if name in trusted_tools else UNTRUSTED,
                PRIVATE if private or name in private_tools else PUBLIC,
                frozenset({f"tool:{name}"}),
            )
        else:
            # The model's own output (assistant), or a role we do not know: it carries
            # everything read so far, and personal data it writes itself.
            label = join(*labels, Label(TRUSTED, PRIVATE if private else PUBLIC, frozenset()))
            for call in message.get("tool_calls") or []:
                call_names[call.get("id")] = (call.get("function") or {}).get("name") or "unknown"
        labels.append(label)

    return labels


def context_label(messages: list[dict], trusted_tools: Iterable[str] = (),
                  private_tools: Iterable[str] = ()) -> Label:
    """The label of whatever the model writes next: the join of the whole conversation."""
    return join(*label_messages(messages, trusted_tools, private_tools))
