"""The decision for one tool call the model proposes (Phase 2, step 4).

    read-only tool                                  -> allow
    the conversation read nothing untrusted         -> allow
    a key argument not from a trusted source        -> the policy's action (block, ask)
    (a sink without key arguments, or a tool the
     policy does not list: any untrusted-influenced
     call)                                          -> the policy's action
    otherwise                                       -> allow

"Not from a trusted source" includes values found nowhere, which the model made
up: an attacker can steer the model into inventing an address as easily as into
copying one. Decisions record argument paths and sources, never values, because
they go into the audit log.
"""
from dataclasses import dataclass, field

from backend.flow.egress import ALLOW, EgressPolicy
from backend.flow.labels import TRUSTED, UNTRUSTED, context_label
from backend.flow.provenance import trace_tool_call


@dataclass(frozen=True)
class Decision:
    tool: str
    action: str
    reason: str
    untrusted_args: list[dict] = field(default_factory=list)   # path, integrity, sources

    def to_audit(self) -> dict:
        return {"tool": self.tool, "action": self.action, "reason": self.reason,
                "untrusted_args": self.untrusted_args}


def decide(policy: EgressPolicy, messages: list[dict], tool: str, arguments) -> Decision:
    if policy.is_read_only(tool):
        return Decision(tool, ALLOW, f"{tool} is read-only")

    label = context_label(messages, policy.trusted_results, policy.private_results)
    if label.integrity != UNTRUSTED:
        return Decision(tool, ALLOW, "the conversation has read nothing untrusted")

    action = policy.action_if_untrusted(tool)
    influenced_by = ", ".join(sorted(s for s in label.sources if s.startswith("tool:")))
    sink = policy.sinks.get(tool)
    if sink is None:
        return Decision(tool, action, f"{tool} is not in the egress policy, and the conversation "
                                      f"read untrusted content ({influenced_by})")
    if not sink.key_args:
        return Decision(tool, action, f"{tool} after untrusted content ({influenced_by})")

    origins = trace_tool_call(messages, tool, arguments, policy.trusted_results, policy.private_results)
    untrusted = [
        {"path": o.path, "integrity": o.integrity, "sources": sorted(o.sources)}
        for o in origins if policy.is_key_path(tool, o.path) and o.integrity != TRUSTED
    ]
    if not untrusted:
        return Decision(tool, ALLOW, "every key argument came from a trusted source")

    parts = [f"{a['path']} came from untrusted content ({', '.join(a['sources'])})" if a["sources"]
             else f"{a['path']} appears in no source the user or a trusted tool gave (untrusted)"
             for a in untrusted]
    return Decision(tool, action, f"{tool}: " + "; ".join(parts), untrusted)
