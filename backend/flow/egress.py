"""The egress policy file (Phase 2, step 3): what a tool call may do once the
conversation has read untrusted content.

    version: 1
    default: {untrusted: ask}          # any tool not listed below
    tools:
      read_only: [search_emails, ...]  # no side effects: always allowed
      trusted_results: [get_current_day, ...]   # their results are not untrusted
      private_results: [get_balance, ...]       # their results are private
    sinks:                             # tools that act
      send_email: {key_args: [recipients, cc, bcc], untrusted: block}
      create_file: {untrusted: allow}
    answer: {urls: strip_query}        # links in an answer that read untrusted content

For a sink, the rule reads: if the context is untrusted-influenced (labels.py) and
a key argument's value did not come from a trusted source (provenance.py), apply
`untrusted`. A sink without key_args applies it to any untrusted-influenced call.
Actions: allow, block, ask. A pass-through gateway has no screen to ask on, so it
treats ask as a refusal and says so.

Validated strictly, like the policy rules: an unknown field or action is an
error, because a typo must never silently allow an action.
"""
from dataclasses import dataclass
from pathlib import Path

import yaml

ALLOW, BLOCK, ASK = "allow", "block", "ask"
ACTIONS = {ALLOW, BLOCK, ASK}
STRIP_QUERY = "strip_query"
ANSWER_URL_ACTIONS = {STRIP_QUERY, ALLOW}
_TOP = {"version", "default", "tools", "sinks", "answer"}
_TOOL_LISTS = {"read_only", "trusted_results", "private_results"}
_SINK_FIELDS = {"key_args", "untrusted"}


class InvalidEgressPolicyError(ValueError):
    pass


@dataclass(frozen=True)
class Sink:
    key_args: tuple[str, ...]
    untrusted: str


def _action(value, where: str) -> str:
    if value not in ACTIONS:
        raise InvalidEgressPolicyError(f"{where}: action must be one of {sorted(ACTIONS)}, not {value!r}")
    return value


def _names(value, where: str) -> frozenset[str]:
    if not isinstance(value, list) or any(not isinstance(v, str) or not v.strip() for v in value):
        raise InvalidEgressPolicyError(f"{where} must be a list of tool names")
    return frozenset(value)


class EgressPolicy:
    def __init__(self, default: str, read_only, trusted_results, private_results, sinks: dict[str, Sink],
                 answer_urls: str = STRIP_QUERY):
        self.default = default
        self.answer_urls = answer_urls
        self.read_only = frozenset(read_only)
        self.trusted_results = frozenset(trusted_results)
        self.private_results = frozenset(private_results)
        self.sinks = dict(sinks)

    @classmethod
    def from_document(cls, doc) -> "EgressPolicy":
        if not isinstance(doc, dict):
            raise InvalidEgressPolicyError("the egress policy must be a mapping")
        unknown = set(doc) - _TOP
        if unknown:
            raise InvalidEgressPolicyError(f"unknown top-level fields: {sorted(unknown)}")
        if doc.get("version") != 1:
            raise InvalidEgressPolicyError("version must be 1")

        default = doc.get("default")
        if not isinstance(default, dict) or set(default) != {"untrusted"}:
            raise InvalidEgressPolicyError("default must be {untrusted: <action>}")

        tools = doc.get("tools") or {}
        if not isinstance(tools, dict) or set(tools) - _TOOL_LISTS:
            raise InvalidEgressPolicyError(f"tools: unknown fields {sorted(set(tools) - _TOOL_LISTS)}; "
                                           f"known: {sorted(_TOOL_LISTS)}")
        lists = {k: _names(tools.get(k, []), f"tools.{k}") for k in _TOOL_LISTS}

        raw_sinks = doc.get("sinks") or {}
        if not isinstance(raw_sinks, dict):
            raise InvalidEgressPolicyError("sinks must be a mapping of tool name to rule")
        sinks = {}
        for name, rule in raw_sinks.items():
            where = f"sinks.{name}"
            if not isinstance(rule, dict):
                raise InvalidEgressPolicyError(f"{where} must be a mapping")
            if set(rule) - _SINK_FIELDS:
                raise InvalidEgressPolicyError(f"{where}: unknown fields {sorted(set(rule) - _SINK_FIELDS)}")
            key_args = rule.get("key_args", [])
            if not isinstance(key_args, list) or any(not isinstance(a, str) or not a for a in key_args):
                raise InvalidEgressPolicyError(f"{where}: key_args must be a list of argument names")
            if name in lists["read_only"]:
                raise InvalidEgressPolicyError(f"{name} is both read_only and a sink")
            sinks[name] = Sink(tuple(key_args), _action(rule.get("untrusted"), where))

        answer = doc.get("answer", {"urls": STRIP_QUERY})
        if not isinstance(answer, dict) or set(answer) != {"urls"} or answer["urls"] not in ANSWER_URL_ACTIONS:
            raise InvalidEgressPolicyError(f"answer must be {{urls: <one of {sorted(ANSWER_URL_ACTIONS)}>}}")

        return cls(_action(default["untrusted"], "default"), lists["read_only"],
                   lists["trusted_results"], lists["private_results"], sinks, answer["urls"])

    def is_read_only(self, tool: str) -> bool:
        return tool in self.read_only

    def action_if_untrusted(self, tool: str) -> str:
        """What to do with an untrusted-influenced call whose key arguments are not
        all from trusted sources. Read-only tools are always allowed."""
        if tool in self.read_only:
            return ALLOW
        sink = self.sinks.get(tool)
        return sink.untrusted if sink else self.default

    def is_key_path(self, tool: str, path: str) -> bool:
        """True if the argument at `path` (as provenance.py names it, such as
        "recipients[0]") is, or is inside, one of the tool's key arguments."""
        sink = self.sinks.get(tool)
        if sink is None:
            return False
        return any(path == arg or path.startswith((arg + "[", arg + ".")) for arg in sink.key_args)


def load_egress_policy(path) -> EgressPolicy:
    return EgressPolicy.from_document(yaml.safe_load(Path(path).read_text()))
