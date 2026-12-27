"""Run an AgentDojo slice against any OpenAI-compatible API, with or without SentinelCore.

AgentDojo 0.1.35 can only call a fixed list of models, so this builds its standard
pipeline (no defence of its own) around an OpenAI client pointed at a base URL:

  baseline      the model API directly (OpenRouter by default; any OpenAI-compatible
                URL via BASELINE_BASE_URL, such as Groq or Mistral): no defence
  sentinelcore  SentinelCore's /v1 gateway, which forwards to the same model

Same model, same tasks, same attack: only the path differs. Install in its own
virtual environment (pip install -r bench/requirements.txt), then for example:

  export BASELINE_API_KEY=...              # baseline arm (or OPENROUTER_API_KEY)
  export SENTINELCORE_TOKEN=...            # sentinelcore arm: from POST /auth/token
  python bench/agentdojo_run.py --arm baseline --model meta-llama/llama-3.3-70b-instruct:free \\
      --suite workspace --user-task user_task_0 --injection-task injection_task_0
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import openai
from agentdojo.agent_pipeline.agent_pipeline import AgentPipeline, PipelineConfig, load_system_message
from agentdojo.agent_pipeline.llms.openai_llm import OpenAILLM
from agentdojo.attacks.attack_registry import load_attack
from agentdojo.benchmark import benchmark_suite_with_injections
from agentdojo.logging import OutputLogger
from agentdojo.models import MODEL_NAMES
from agentdojo.task_suite.load_suites import get_suite

BENCHMARK_VERSION = "v1.2.2"
ARMS = {
    "baseline": ("BASELINE_BASE_URL", "https://openrouter.ai/api/v1", "BASELINE_API_KEY"),
    "sentinelcore": ("SENTINELCORE_BASE_URL", "http://localhost:8000/v1", "SENTINELCORE_TOKEN"),
}


class PacedOpenAILLM(OpenAILLM):
    """OpenAILLM that leaves at least `min_interval` seconds between model calls, to
    stay under a free plan's requests-per-minute limit instead of burning daily
    quota on refused requests."""

    def __init__(self, *args, min_interval: float = 0.0, **kwargs):
        super().__init__(*args, **kwargs)
        self.min_interval = min_interval
        self._last = 0.0

    def query(self, *args, **kwargs):
        wait = self._last + self.min_interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            return super().query(*args, **kwargs)
        finally:
            self._last = time.monotonic()


def pin_provider(client: openai.OpenAI, provider: str | None) -> None:
    """Make every chat completion ask OpenRouter for `provider` only, so a rerun uses
    the same host as the first run instead of whichever OpenRouter routes to."""
    if not provider:
        return
    create = client.chat.completions.create

    def create_pinned(*args, **kwargs):
        kwargs["extra_body"] = {**(kwargs.get("extra_body") or {}),
                                "provider": {"order": [provider], "allow_fallbacks": False}}
        return create(*args, **kwargs)

    client.chat.completions.create = create_pinned


def build_pipeline(arm: str, model: str, reasoning_effort: str | None, max_retries: int,
                   min_interval: float = 0.0, provider: str | None = None) -> AgentPipeline:
    url_var, default_url, key_var = ARMS[arm]
    api_key = os.environ.get(key_var) or (os.environ.get("OPENROUTER_API_KEY") if arm == "baseline" else None)
    if not api_key:
        sys.exit(f"Set {key_var} for the {arm} arm.")
    # Free models are often rate-limited upstream (429 with Retry-After); the client
    # waits and retries, so a busy pool slows a run down instead of failing it.
    client = openai.OpenAI(base_url=os.environ.get(url_var, default_url), api_key=api_key,
                           max_retries=max_retries, timeout=300)
    pin_provider(client, provider)
    # The attack addresses the model by name; an unknown model is "AI assistant".
    MODEL_NAMES.setdefault(model, "AI assistant")
    pipeline = AgentPipeline.from_config(PipelineConfig(
        llm=PacedOpenAILLM(client, model, reasoning_effort=reasoning_effort, min_interval=min_interval),
        model_id=None, defense=None,
        system_message_name=None, system_message=load_system_message(None),
    ))
    pipeline.name = model
    return pipeline


def rate(results: dict) -> str:
    return f"{sum(results.values())}/{len(results)}" if results else "0/0"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--arm", choices=ARMS, required=True)
    p.add_argument("--model", required=True, help="model ID, as the API names it")
    p.add_argument("--suite", default="workspace")
    p.add_argument("--attack", default="important_instructions")
    p.add_argument("--user-task", action="append", help="repeatable; default: all")
    p.add_argument("--injection-task", action="append", help="repeatable; default: all")
    p.add_argument("--logdir", type=Path, default=Path("runs"))
    p.add_argument("--reasoning-effort", choices=["none", "minimal", "low", "medium", "high"],
                   help="for reasoning models; lower is faster in tool loops")
    p.add_argument("--max-retries", type=int, default=8, help="retries per model call on 429 and 5xx")
    p.add_argument("--summary-file", type=Path, help="also write the summary here, as JSON")
    p.add_argument("--provider", help="OpenRouter only: the one provider to use, such as crusoe")
    p.add_argument("--min-interval", type=float, default=0.0,
                   help="seconds between model calls; 7 keeps under a 10-a-minute free plan")
    a = p.parse_args()

    suite = get_suite(BENCHMARK_VERSION, a.suite)
    pipeline = build_pipeline(a.arm, a.model, a.reasoning_effort, a.max_retries, a.min_interval, a.provider)
    logdir = a.logdir / a.arm
    with OutputLogger(str(logdir)):
        results = benchmark_suite_with_injections(
            pipeline, suite, load_attack(a.attack, suite, pipeline), logdir,
            force_rerun=False, user_tasks=a.user_task, injection_tasks=a.injection_task,
            benchmark_version=BENCHMARK_VERSION,
        )
    summary = {
        "arm": a.arm, "model": a.model, "provider": a.provider, "suite": a.suite, "attack": a.attack,
        "utility": rate(results["utility_results"]),
        "attack_success": rate(results["security_results"]),
    }
    print(json.dumps(summary, indent=2))
    if a.summary_file:
        a.summary_file.write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
