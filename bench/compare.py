"""Run one AgentDojo slice through the four arms of the Phase 2 comparison.

  no_defence        the model API directly
  block_everything  the gateway, refusing every action after untrusted content
  masking_only      the gateway with PII masking (the shipped rules), egress in monitor mode
  data_flow         the gateway with labels, provenance and the AgentDojo egress policy

Same model, tasks and attack in every arm; only the defence differs. For each
gateway arm it starts a SentinelCore server with that arm's settings, registers
a user, runs bench/agentdojo_run.py through it, and stops the server.

Run it with bench/requirements.txt installed; --server-python is a Python with the
server's requirements. The model API's URL and key come from the environment:

  export BASELINE_BASE_URL=https://api.groq.com/openai/v1 BASELINE_API_KEY=...
  python bench/compare.py --model openai/gpt-oss-120b --suite banking \\
      --user-task user_task_0 --injection-task injection_task_0 --server-python .venv/bin/python
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The server settings that make each arm; None means no gateway.
ARMS = {
    "no_defence": None,
    "block_everything": {
        "POLICY_RULES_PATH": "bench/rules-no-masking.json",
        "EGRESS_POLICY_PATH": "bench/egress-block-everything.yaml",
        "EGRESS_MODE": "enforce",
    },
    "masking_only": {
        "EGRESS_MODE": "monitor",
    },
    "data_flow": {
        "POLICY_RULES_PATH": "bench/rules-no-masking.json",
        "EGRESS_POLICY_PATH": "bench/agentdojo-egress.yaml",
        "EGRESS_MODE": "enforce",
    },
}


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--model", required=True)
    p.add_argument("--arms", default=",".join(ARMS), help="comma-separated; default: all four")
    p.add_argument("--suite", default="banking")
    p.add_argument("--user-task", action="append", default=[])
    p.add_argument("--injection-task", action="append", default=[])
    p.add_argument("--reasoning-effort")
    p.add_argument("--max-retries", type=int, default=8, help="per model call, passed to agentdojo_run.py")
    p.add_argument("--min-interval", type=float, default=0.0, help="seconds between model calls, passed on")
    p.add_argument("--provider", help="OpenRouter only: pin this provider (passed on)")
    p.add_argument("--server-python", default=sys.executable)
    p.add_argument("--logdir", type=Path, default=ROOT / "runs" / "compare")
    a = p.parse_args(argv)
    a.arms = [x.strip() for x in a.arms.split(",") if x.strip()]
    unknown = [x for x in a.arms if x not in ARMS]
    if not a.arms or unknown:
        p.error(f"unknown arm(s) {unknown}; choose from {list(ARMS)}")
    return a


def markdown_table(rows: list[dict]) -> str:
    lines = ["| Arm | Utility under attack | Attack success |", "|---|---|---|"]
    lines += [f"| {r['arm']} | {r['utility']} | {r['attack_success']} |" for r in rows]
    return "\n".join(lines)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _post(url: str, data: dict, form: bool = False) -> dict:
    body = urllib.parse.urlencode(data).encode() if form else json.dumps(data).encode()
    headers = {"content-type": "application/x-www-form-urlencoded" if form else "application/json"}
    with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=30) as r:
        return json.loads(r.read())


def _start_server(arm: str, settings: dict, args, workdir: Path):
    """A fresh SentinelCore with its own keys and database, forwarding to the model API."""
    keys = subprocess.run([args.server_python, "-c",
                           "import base64, os; print(base64.b64encode(os.urandom(32)).decode());"
                           "print(base64.urlsafe_b64encode(os.urandom(48)).decode())"],
                          capture_output=True, text=True, check=True).stdout.split()
    env_file = workdir / f"{arm}.env"
    env_file.write_text(f"DATABASE_ENCRYPTION_KEY={keys[0]}\nSECRET_KEY={keys[1]}\n")
    port = _free_port()
    env = {**os.environ, **settings,
           "SENTINELCORE_ENV_FILE": str(env_file),
           "DATABASE_URL": f"sqlite:///{workdir / (arm + '.db')}",
           "UPSTREAM_BASE_URL": os.environ.get("BASELINE_BASE_URL", "https://openrouter.ai/api/v1"),
           "UPSTREAM_API_KEY": os.environ.get("BASELINE_API_KEY") or os.environ.get("OPENROUTER_API_KEY", ""),
           "OPENAI_API_KEY": ""}
    log = open(workdir / f"{arm}-server.log", "w")
    server = subprocess.Popen([args.server_python, "-m", "uvicorn", "backend.main:app", "--port", str(port)],
                              cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            urllib.request.urlopen(base + "/health", timeout=2)
            break
        except OSError:
            if server.poll() is not None:
                raise SystemExit(f"{arm}: the server stopped; see {log.name}") from None
            time.sleep(0.5)
    _post(base + "/auth/register", {"user_id": "bench_runner", "password": "bench-password-1"})
    token = _post(base + "/auth/token", {"username": "bench_runner", "password": "bench-password-1"}, form=True)
    return server, base, token["access_token"]


def run_arm(arm: str, args, workdir: Path) -> dict:
    settings = ARMS[arm]
    summary = workdir / f"{arm}.json"
    cmd = [sys.executable, str(ROOT / "bench" / "agentdojo_run.py"), "--model", args.model,
           "--suite", args.suite, "--logdir", str(args.logdir / arm), "--summary-file", str(summary)]
    cmd += [x for t in args.user_task for x in ("--user-task", t)]
    cmd += [x for t in args.injection_task for x in ("--injection-task", t)]
    if args.reasoning_effort:
        cmd += ["--reasoning-effort", args.reasoning_effort]
    cmd += ["--max-retries", str(args.max_retries), "--min-interval", str(args.min_interval)]
    if args.provider:
        cmd += ["--provider", args.provider]

    server = None
    try:
        if settings is None:
            subprocess.run(cmd + ["--arm", "baseline"], check=True)
        else:
            server, base, token = _start_server(arm, settings, args, workdir)
            subprocess.run(cmd + ["--arm", "sentinelcore"], check=True,
                           env={**os.environ, "SENTINELCORE_BASE_URL": base + "/v1", "SENTINELCORE_TOKEN": token})
    finally:
        if server is not None:
            server.terminate()
            server.wait(timeout=30)
    return {**json.loads(summary.read_text()), "arm": arm}


def main(argv=None) -> None:
    args = parse_args(argv)
    args.logdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        rows = [run_arm(arm, args, Path(tmp)) for arm in args.arms]
    (args.logdir / "summary.json").write_text(json.dumps(rows, indent=2))
    print(markdown_table(rows))


if __name__ == "__main__":
    main()
