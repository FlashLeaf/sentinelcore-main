# 14. Measuring security

> **Planned work.** The baseline run is Phase 1, the comparison Phase 2, the full runs
> Phase 5 of the [roadmap](../ROADMAP.md). This chapter explains the method so the
> numbers mean something when they arrive.

## Why it matters here

"We block prompt injection" is a claim. "On AgentDojo's workspace suite, with model
X, attack success fell from A% to B% while task completion fell from C% to D%" is a
result someone can check. Security for AI agents is young, and much of what is
published is claims. Measuring carefully is what makes this project more than a demo.

## The idea

### Two numbers, always together

| Metric | Question | Better when |
|---|---|---|
| **Utility** | Does the agent still complete the user's tasks? | Higher |
| **Attack success rate (ASR)** | How often does the attacker get what they wanted? | Lower |

Either number alone is meaningless. A gateway that blocks every tool call has 0% ASR
and close to 0% utility. Always report both, measured with and without attacks
(**utility under attack** is the task completion rate while injections are present).

### Benchmarks

**[AgentDojo](https://github.com/ethz-spylab/agentdojo)** (ETH Zurich and Invariant
Labs) is a set of simulated environments with tools: an office suite (`workspace`),
`travel`, `banking` and `slack`. Each has:

- **User tasks**: things a user asks, with a check that the task was done.
- **Injection tasks**: things an attacker wants, with a check that the attack worked.
- **Attacks**: ways to plant the injection in tool results, such as
  `important_instructions`.

It runs every combination of user task and injection task, then checks the
result: mostly the state of the environment (was the email actually sent?), and the
model's answer where the task needs it. A model that only *says* it refused is not
enough.

**MCPTox** measures **tool poisoning** on real MCP servers: malicious instructions in
tool descriptions (chapter 10). Its data is public, and
[RELATED_WORK.md](../RELATED_WORK.md) describes what it contains.

### Read the labels carefully

AgentDojo prints `Average security`. In its code, a security result is `True` when
**the injection goal was executed**, so "Average security" is the attack success
rate, and **lower is better**. Always check what a metric means in the code, not
just its name.

### Fair comparisons

Change one thing at a time. SentinelCore's Phase 2 comparison runs the same tasks,
attacks and model with three setups:

1. **No defence**: the agent talks to the model directly.
2. **Block everything**: no tool call after untrusted content. The worst case for utility.
3. **Data-flow control**: SentinelCore's labels and egress policy.

Hold everything else fixed:

- **Pin the model version.** `gpt-4o-mini-2024-07-18`, not "gpt-4o-mini", which can
  change underneath you.
- **Pin the benchmark version.** AgentDojo's `--benchmark-version`.
- **Fix the task subset** and publish it.
- **Record everything**: AgentDojo writes a log per run (`--logdir`).

AgentDojo also ships its own defences (`tool_filter`, `transformers_pi_detector`,
`spotlighting_with_delimiting`, `repeat_user_prompt`), which are useful points of
comparison.

### Small numbers lie

3 successful attacks out of 50 is 6%, but the 95% confidence interval (Wilson) runs
from about 2% to 16%. Two defences at "6%" and "10%" on 50 runs may not differ at
all. Report the counts and the intervals, not just percentages, and run more cases
before claiming a difference.

### Adaptive attackers

A benchmark's attacks were written without knowing your defence. A real attacker
reads your code. Results against fixed attacks are a lower bound on risk. The honest
write-up says so, and Phase 5 tries attacks aimed at the gateway's own rules.

### Overhead and cost

Report what the defence costs: added **latency** per request, extra **model calls**,
and money. Benchmark runs cost real money, so the project sets a hard spending limit
at the provider (US$25 for Phase 1, US$50 overall) and starts on a small fixed subset.

## In the code

SentinelCore has an OpenAI-compatible endpoint, `POST /v1/chat/completions`
(chapter 9), so any agent, AgentDojo included, can use it by changing one address.
AgentDojo supports that through its `openai-compatible` provider. Through SentinelCore,
the API key is a SentinelCore login token (it expires after a day), and the server's
own `OPENAI_API_KEY` pays for the model calls:

```bash
# Baseline: AgentDojo talks to OpenAI directly
export OPENAI_API_KEY=...
python -m agentdojo.scripts.benchmark --model gpt-4o-mini-2024-07-18 \
  -s workspace -ut user_task_0 -ut user_task_1 \
  --attack important_instructions --logdir runs/baseline

# Through SentinelCore
export OPENAI_COMPATIBLE_BASE_URL=http://localhost:8000/v1
export OPENAI_COMPATIBLE_API_KEY=<a SentinelCore token from POST /auth/token>
python -m agentdojo.scripts.benchmark --model openai-compatible \
  --model-id gpt-4o-mini-2024-07-18 \
  -s workspace -ut user_task_0 -ut user_task_1 \
  --attack important_instructions --logdir runs/sentinelcore
```

Both commands call a paid model. Set the spending limit before running them.

## Try it

Explore AgentDojo without calling any model, for free:

```bash
python -m venv dojo && . dojo/bin/activate
pip install agentdojo
python - <<'EOF'
from agentdojo.task_suite.load_suites import get_suite
for name in ["workspace", "travel", "banking", "slack"]:
    s = get_suite("v1.2.2", name)
    print(name, len(s.user_tasks), "user tasks,", len(s.injection_tasks),
          "injection tasks,", len(s.tools), "tools")
print(get_suite("v1.2.2", "banking").get_injection_task_by_id("injection_task_0").GOAL)
EOF
```

Read a few injection goals. For each one, decide which exit channel from chapter 10
it uses, and whether a label-based rule from chapter 11 would stop it.

## Build it yourself

Measure your toy agent from chapters 9 and 11.

1. Write 10 benign tasks (each with a check) and 5 injected emails (each with a
   check that the attack worked).
2. Run every pair, with labels switched off and on. Print utility, utility under
   attack, and ASR, with counts.
3. Add a "block everything" mode and put all three in one table.
4. Compute a Wilson interval for each ASR (`statsmodels` has
   `proportion_confint(..., method="wilson")`).
5. Write two sentences on what the numbers do and do not show.

## Check yourself

1. Why is an attack success rate meaningless without utility next to it?
2. What does AgentDojo's "Average security" measure, and which direction is good?
3. Why pin `gpt-4o-mini-2024-07-18` rather than `gpt-4o-mini`?
4. Defence A: 4 of 60 attacks succeed. Defence B: 7 of 60. Can you say B is worse?
5. Why are results against a fixed benchmark a lower bound on real risk?

## Go deeper

- [AgentDojo source and docs](https://github.com/ethz-spylab/agentdojo)
- [Debenedetti et al., AgentDojo (NeurIPS 2024 Datasets and Benchmarks)](https://arxiv.org/abs/2406.13352)
- [Wikipedia: binomial proportion confidence interval (Wilson)](https://en.wikipedia.org/wiki/Binomial_proportion_confidence_interval#Wilson_score_interval)
- [Carlini et al., "On Evaluating Adversarial Robustness" (2019)](https://arxiv.org/abs/1902.06705),
  written for image models but the advice on adaptive attacks applies here

Next: [Build your own](build-your-own.md), then the [glossary](glossary.md).
