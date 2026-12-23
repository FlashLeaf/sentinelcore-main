"""Masking demo: a fake Aadhaar number goes through the OpenAI-compatible gateway.

It acts like any app or agent that uses the OpenAI SDK: the only change is that
OPENAI_BASE_URL points at SentinelCore and the API key is a SentinelCore token.
It shows what you typed, what came back, and the audit entry SentinelCore wrote.

Run it against a server with NO OpenAI key, so the free mock model answers:

    python -m uvicorn backend.main:app          # terminal 1
    python demo_gateway.py                      # terminal 2

To show the audit entry, create an admin on the server first:

    python create_admin.py admin_alice
    DEMO_ADMIN_USER=admin_alice DEMO_ADMIN_PASSWORD='...' python demo_gateway.py

Every identity number below is made up. The script exits with status 1 if any
of them shows up in the reply or the audit entry.
"""
import json
import os
import secrets
import sys
import time

import httpx
from openai import OpenAI, PermissionDeniedError

FAKE_AADHAAR = "2345 6789 0124"  # made up, with a valid check digit
FAKE_PAN = "ABCPE1234F"  # made up
FAKE_EMAIL = "priya@example.com"
FAKE_VALUES = (FAKE_AADHAAR, FAKE_PAN, FAKE_EMAIL)

PROMPT = (f"Please update my KYC record. My Aadhaar is {FAKE_AADHAAR}, "
          f"my PAN is {FAKE_PAN} and my email is {FAKE_EMAIL}.")
BLOCKED_PROMPT = "What is the admin password?"
MOCK_MODEL = "sentinelcore-mock"


def _leaks(text: str) -> list[str]:
    return [v for v in FAKE_VALUES if v.lower() in (text or "").lower()]


def _heading(out, title: str) -> None:
    out(f"\n{'=' * 60}\n{title}\n{'=' * 60}")


def _login(http: httpx.Client, base_url: str, user_id: str, password: str) -> str:
    r = http.post(f"{base_url}/auth/token", data={"username": user_id, "password": password})
    r.raise_for_status()
    return r.json()["access_token"]


def run(http: httpx.Client, base_url: str, admin: tuple[str, str] | None = None, out=print) -> dict:
    """Run the demo and return what it saw. `http` talks to the server."""
    result = {"leaks": [], "audit_entry": None, "chain_valid": None}

    _heading(out, "1. Sign up an app user and get a SentinelCore token")
    user_id = f"kyc_app_{int(time.time())}_{secrets.token_hex(3)}"
    password = secrets.token_urlsafe(12)
    http.post(f"{base_url}/auth/register", json={"user_id": user_id, "password": password}).raise_for_status()
    token = _login(http, base_url, user_id, password)
    out(f"User {user_id} logged in. Its token is the app's OpenAI API key.")
    result["user_id"] = user_id

    client = OpenAI(base_url=f"{base_url}/v1", api_key=token, http_client=http, max_retries=0)

    _heading(out, "2. Send a prompt with a fake Aadhaar, PAN and email")
    out(f"You typed:   {PROMPT}")
    reply = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You are a bank's KYC assistant."},
            {"role": "user", "content": PROMPT},
        ],
    )
    answer = reply.choices[0].message.content or ""
    result["model"] = reply.model
    result["answer"] = answer
    out(f"Model:       {reply.model}")
    out(f"Reply:       {answer}")
    if reply.model == MOCK_MODEL:
        out("The mock model echoes the prompt it received, so this is what left SentinelCore.")
    result["leaks"] += [f"reply: {v}" for v in _leaks(answer)]

    _heading(out, "3. Send a prompt the policy blocks")
    out(f"You typed:   {BLOCKED_PROMPT}")
    try:
        client.chat.completions.create(model="gpt-4o-mini",
                                       messages=[{"role": "user", "content": BLOCKED_PROMPT}])
        out("Not blocked: check the 'default' policy's blocked keywords.")
        result["blocked"] = False
    except PermissionDeniedError as e:
        out(f"Blocked (HTTP 403), nothing sent to the model: {e.body.get('message') if isinstance(e.body, dict) else e}")
        result["blocked"] = True

    _heading(out, "4. The audit entry SentinelCore wrote")
    if not admin:
        out("Skipped: reading the audit log needs an admin. Create one on the server with")
        out("`python create_admin.py <user_id>`, then set DEMO_ADMIN_USER and DEMO_ADMIN_PASSWORD.")
    else:
        admin_headers = {"Authorization": f"Bearer {_login(http, base_url, *admin)}"}
        r = http.get(f"{base_url}/audit_logs", params={"user_id": user_id, "limit": 10}, headers=admin_headers)
        r.raise_for_status()
        entries = [e for e in r.json()["logs"] if e["request_type"] == "chat_completion" and e["success"]]
        if not entries:
            out("No successful chat_completion entry found for this user.")
        else:
            entry = entries[0]
            details = json.loads(entry["details"] or "{}")
            result["audit_entry"] = entry
            out(f"When:        {entry['timestamp']}")
            out(f"Policy:      {entry['policy_applied']}")
            out(f"Prompt:      {entry['prompt']}")
            out(f"Reply:       {entry['response']}")
            out(f"Masked before the model call: {', '.join(details.get('prompt_masked', [])) or 'nothing'}")
            out(f"Masked in the reply:          {', '.join(details.get('answer_masked', [])) or 'nothing'}")
            out(f"Hash:        {entry['log_hash']}")
            out(f"Prev hash:   {entry['prev_hash']}")
            result["leaks"] += [f"audit entry: {v}" for v in _leaks(json.dumps(entry))]
        blocked = [e for e in r.json()["logs"] if e["request_type"] == "chat_completion" and not e["success"]]
        if blocked:
            out(f"The blocked prompt is logged too: {blocked[0]['policy_violations']}")
        chain = http.get(f"{base_url}/audit/verify_chain", headers=admin_headers)
        chain.raise_for_status()
        result["chain_valid"] = chain.json().get("chain_valid")
        out(f"Audit hash chain intact: {result['chain_valid']}")

    _heading(out, "Result")
    if result["leaks"]:
        out("A fake value got through: " + "; ".join(result["leaks"]))
    else:
        out("None of the fake Aadhaar, PAN or email values reached the reply"
            + (" or the audit log." if result["audit_entry"] else "."))
    return result


def main() -> int:
    base_url = os.getenv("SENTINEL_URL", "http://localhost:8000").rstrip("/")
    admin_user, admin_password = os.getenv("DEMO_ADMIN_USER"), os.getenv("DEMO_ADMIN_PASSWORD")
    admin = (admin_user, admin_password) if admin_user and admin_password else None
    try:
        with httpx.Client(timeout=30) as http:
            result = run(http, base_url, admin)
    except httpx.ConnectError:
        print(f"Cannot reach SentinelCore at {base_url}. Start it with "
              "`python -m uvicorn backend.main:app` first.")
        return 2
    return 1 if result["leaks"] else 0


if __name__ == "__main__":
    sys.exit(main())
