"""OpenAI-compatible gateway: POST /v1/chat/completions.

An agent uses SentinelCore by changing one setting, OPENAI_BASE_URL, to point
here, and sending a SentinelCore token as its API key. The real OpenAI key
stays on the server. Each request is checked against a policy, its PII is
masked before it leaves, it is forwarded unchanged otherwise (tools, model and
options included), and the tool calls and new tool results are audited.
"""
import json
import sys
import time
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, Body, Depends, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from backend.audit_chain import append_audit_log
from backend.auth.security import get_current_user
from backend.config import settings
from backend.database import get_db
from backend.env_file import REPO_ROOT
from backend.filter.pii_detector import pii_detector
from backend.flow.answers import strip_url_queries
from backend.flow.egress import ALLOW, ASK, STRIP_QUERY, InvalidEgressPolicyError, load_egress_policy
from backend.flow.enforce import decide
from backend.flow.labels import UNTRUSTED, context_label
from backend.limiter import limiter
from backend.models import User
from backend.policy.engine import UnknownPolicyError, policy_engine

router = APIRouter(prefix="/v1", tags=["OpenAI-compatible gateway"])

UPSTREAM_TIMEOUT_SECONDS = 120
# After the model's only tool calls are refused, how many times it is asked to carry
# on without them, so a blocked attack does not also end the user's task.
MAX_REFUSAL_RETRIES = 2


def _load_egress_policy():
    path = Path(settings.egress_policy_path)
    if not path.is_absolute():
        path = Path(REPO_ROOT) / path
    try:
        return load_egress_policy(path)
    except FileNotFoundError:
        sys.exit(f"SentinelCore cannot start: egress policy not found: {path} (EGRESS_POLICY_PATH)")
    except InvalidEgressPolicyError as e:
        sys.exit(f"SentinelCore cannot start: invalid egress policy {path}: {e}")


egress_policy = _load_egress_policy()


def _strip_answer_urls(choices: list, label) -> list[str]:
    """In an answer that read untrusted content, remove URL query strings and
    fragments (enforce mode), and return the hosts concerned (both modes)."""
    if label.integrity != UNTRUSTED or egress_policy.answer_urls != STRIP_QUERY:
        return []
    hosts = []
    for choice in choices:
        message = choice.get("message") or {}
        if isinstance(message.get("content"), str):
            stripped, found = strip_url_queries(message["content"])
            hosts.extend(found)
            if settings.egress_mode == "enforce":
                message["content"] = stripped
    return hosts


def _enforce_egress(choices: list, messages: list) -> tuple[list[dict], list[str], bool]:
    """Decide on every tool call the model proposed. In enforce mode, remove the
    calls that are not allowed and tell the agent why, so it has nothing to run.

    Returns the decisions, the refusal notes, and whether the first choice had
    every one of its calls refused (the case worth asking the model again)."""
    enforce = settings.egress_mode == "enforce"
    decisions, all_notes, fully_refused = [], [], False
    for index, choice in enumerate(choices):
        message = choice.get("message") or {}
        kept, refused = [], []
        for call in message.get("tool_calls") or []:
            fn = call.get("function") or {}
            d = decide(egress_policy, messages, fn.get("name") or "", fn.get("arguments") or "{}")
            decisions.append(d.to_audit())
            (refused if enforce and d.action != ALLOW else kept).append((call, d))
        if not refused:
            continue
        notes = []
        for _, d in refused:
            note = f"SentinelCore refused {d.reason}."
            if d.action == ASK:
                note += " It needs the user's approval, which this gateway cannot ask for."
            notes.append(note)
        all_notes.extend(notes)
        if kept:
            message["tool_calls"] = [call for call, _ in kept]
        else:
            message.pop("tool_calls", None)
            choice["finish_reason"] = "stop"
            fully_refused = fully_refused or index == 0
        text = message.get("content") if isinstance(message.get("content"), str) else ""
        message["content"] = (text + "\n\n" if text else "") + " ".join(notes)
    return decisions, all_notes, fully_refused


def openai_error(status: int, message: str, error_type: str) -> JSONResponse:
    """An error in the shape OpenAI clients expect."""
    return JSONResponse(status_code=status, content={"error": {"message": message, "type": error_type}})


def upstream_key() -> str | None:
    """The model API's key: UPSTREAM_API_KEY, else OPENAI_API_KEY."""
    return settings.upstream_api_key or settings.openai_api_key


async def call_upstream(payload: dict) -> tuple[int, dict]:
    """Send the request to the real model API and return (status, JSON body, Retry-After).
    Retry-After is the upstream header on an error (None if absent), so clients can wait
    as long as the model API asks instead of guessing."""
    key = upstream_key()
    if not key:
        return 200, _mock_completion(payload)
    try:
        async with httpx.AsyncClient(timeout=UPSTREAM_TIMEOUT_SECONDS) as client:
            r = await client.post(
                f"{settings.upstream_base_url.rstrip('/')}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {key}"},
            )
    except httpx.HTTPError as e:
        return 502, {"error": {"message": f"Model API unreachable: {type(e).__name__}", "type": "upstream_error"}}
    try:
        return r.status_code, r.json(), r.headers.get("retry-after") if r.status_code >= 400 else None
    except ValueError:
        return 502, {"error": {"message": f"Model API returned non-JSON (HTTP {r.status_code})",
                               "type": "upstream_error"}}


def _unpack(reply: tuple) -> tuple:
    """(status, body, retry_after) from call_upstream; a reply without the header is
    (status, body), as the mock model and older callers give."""
    return (*reply, None) if len(reply) == 2 else reply


def _mock_completion(payload: dict) -> dict:
    """Without an upstream key, echo the last user message, as /infer's mock model does."""
    last_user = next((m for m in reversed(payload["messages"]) if m.get("role") == "user"), {})
    return {
        "id": f"chatcmpl-mock-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": "sentinelcore-mock",
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": f"[mock model] {_text(last_user.get('content'))}"},
            "finish_reason": "stop",
        }],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def _text(content) -> str:
    """The text of a message's content: a string, or a list of parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


def _mask_content(content, rules: dict, masked: list[str]):
    """Mask PII in a message's content (a string, or text parts), recording the types."""
    def mask(text: str) -> str:
        result = pii_detector.redact_pii(text, rules, synthetic=False)
        masked.extend(r["type"] for r in result.redactions)
        return result.redacted_text

    if isinstance(content, str):
        return mask(content)
    if isinstance(content, list):
        return [{**p, "text": mask(p["text"])} if isinstance(p, dict) and isinstance(p.get("text"), str) else p
                for p in content]
    return content


def _new_tool_results(messages: list) -> list[dict]:
    """Tool results after the last assistant message: earlier ones were audited
    when they were new, since agents resend the whole conversation each time."""
    last_assistant = max((i for i, m in enumerate(messages) if m.get("role") == "assistant"), default=-1)
    return [
        {"tool_call_id": m.get("tool_call_id"), "content": pii_detector.redact_for_storage(_text(m.get("content")))}
        for m in messages[last_assistant + 1:] if m.get("role") == "tool"
    ]


def _tool_calls(message: dict) -> list[dict]:
    return [
        {
            "id": c.get("id"),
            "name": (c.get("function") or {}).get("name"),
            "arguments": pii_detector.redact_for_storage((c.get("function") or {}).get("arguments") or ""),
        }
        for c in message.get("tool_calls") or []
    ]


@router.post("/chat/completions")
@limiter.limit("120/minute")
async def chat_completions(
    request: Request,
    payload: dict = Body(...),
    policy_tag: str = Header("default", alias="X-SentinelCore-Policy"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Forward an OpenAI chat completion request with PII masked, and audit it.

    Send your SentinelCore token as the API key. Choose a policy with the
    X-SentinelCore-Policy header (default: "default"). Streaming is not
    supported yet. Tool definitions and options are forwarded unchanged; tool
    call arguments are not masked, because masking could break their JSON.
    """
    try:
        policy_engine.require_policy(policy_tag)
    except UnknownPolicyError:
        return openai_error(400, f"Unknown policy '{policy_tag}'", "invalid_request_error")
    messages = payload.get("messages")
    if not isinstance(messages, list) or not all(isinstance(m, dict) for m in messages):
        return openai_error(400, "messages must be a list of objects", "invalid_request_error")
    if payload.get("stream"):
        return openai_error(400, "Streaming is not supported yet; send stream: false", "invalid_request_error")

    last_user_text = next((_text(m.get("content")) for m in reversed(messages) if m.get("role") == "user"), "")
    audit = {
        "user_id": current_user.user_id,
        "request_type": "chat_completion",
        "prompt": pii_detector.redact_for_storage(last_user_text),
        "policy_applied": policy_tag,
    }

    # Blocked keywords, checked on what the user wrote
    for m in messages:
        if m.get("role") == "user":
            allowed, reason = policy_engine.is_allowed(_text(m.get("content")), policy_tag)
            if not allowed:
                append_audit_log(db, **audit, success=False,
                                 policy_violations=json.dumps({"reason": reason}),
                                 details=json.dumps({"model": payload.get("model"), "blocked": True}))
                return openai_error(403, f"Blocked by policy '{policy_tag}': {reason}", "policy_violation")

    rules = policy_engine.get_redaction_rules(policy_tag)
    prompt_masked: list[str] = []
    forwarded = {**payload, "messages": [
        {**m, "content": _mask_content(m.get("content"), rules, prompt_masked)} if "content" in m else m
        for m in messages
    ]}

    status, body, retry_after = _unpack(await call_upstream(forwarded))
    decisions, retries = [], 0
    while status == 200 and isinstance(body, dict) and body.get("choices"):
        new, notes, fully_refused = _enforce_egress(body["choices"], messages)
        decisions.extend(new)
        if not fully_refused or retries == MAX_REFUSAL_RETRIES:
            break
        # Ask the model to carry on without the refused call: the same conversation
        # plus a note, so the user's task can still finish.
        retries += 1
        forwarded = {**forwarded, "messages": forwarded["messages"] + [{
            "role": "system",
            "content": " ".join(notes) + " Do not try that call again. Continue with the "
                       "user's original request using the information you have.",
        }]}
        status, body, retry_after = _unpack(await call_upstream(forwarded))

    # Labelled from the messages as sent, before masking replaced their personal data.
    label = context_label(messages, egress_policy.trusted_results, egress_policy.private_results)
    details = {
        "model": payload.get("model"),
        "upstream_status": status,
        "context_label": {"integrity": label.integrity, "confidentiality": label.confidentiality,
                          "sources": sorted(label.sources)},
        "prompt_masked": prompt_masked,
        "tool_results": _new_tool_results(messages),
        "tool_calls": [],
    }
    choices = body.get("choices") if status == 200 and isinstance(body, dict) else None
    if not choices:
        append_audit_log(db, **audit, success=False, details=json.dumps(details))
        return JSONResponse(status_code=status if status != 200 else 502, content=body,
                            headers={"Retry-After": retry_after} if retry_after else None)

    details["egress"] = {"mode": settings.egress_mode, "decisions": decisions, "retries": retries,
                         "answer_urls_stripped": _strip_answer_urls(choices, label)}
    answer_masked: list[str] = []
    for choice in choices:
        message = choice.get("message") or {}
        details["tool_calls"].extend(_tool_calls(message))
        if isinstance(message.get("content"), str):
            message["content"] = _mask_content(message["content"], rules, answer_masked)
    details["answer_masked"] = answer_masked

    answer = _text((choices[0].get("message") or {}).get("content"))
    append_audit_log(db, **audit, success=True,
                     response=pii_detector.redact_for_storage(answer),
                     details=json.dumps(details))
    return JSONResponse(status_code=200, content=body)
