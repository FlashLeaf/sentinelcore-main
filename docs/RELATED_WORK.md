# Related work

What already exists for protecting AI agents from prompt injection and data leaks,
what SentinelCore borrows, and where it differs. Phase 1 of the
[roadmap](ROADMAP.md). Read with [THREAT_MODEL.md](THREAT_MODEL.md).

How the facts were checked:

- **From the code and data.** CaMeL, FIDES and AgentDojo are open source, and
  MCPTox publishes its data. Designs, names and counts below come from their
  repositories, at the commits listed at the end, and from running AgentDojo's package.
- **From the papers.** Every result is quoted from the latest version of the paper
  on arXiv and was checked against its text. The last section lists each number and
  where it appears.

## The problem

An agent reads untrusted content (email, web pages, tool results) and can act (send
email, call APIs). Text in that content can steer the model: **indirect prompt
injection**. Two families of defence exist:

1. **Detect** the injection: classifiers, filters, prompt formatting. Cheap to add,
   but probabilistic, and an attacker can adapt to a fixed detector.
2. **Contain** it by design: assume the model will sometimes be fooled, and control
   what a fooled model can do, usually by tracking where data came from and checking
   tool calls against a policy. This is **information flow control** (IFC).

CaMeL and FIDES are two well-known designs of the second family. AgentDojo and MCPTox
measure how well any defence works. SentinelCore belongs to the second family.

## CaMeL

*Defeating Prompt Injections by Design.* Debenedetti, Shumailov, Fan, Hayes, Carlini,
Fabian, Kern, Shi, Terzis and Tramèr (Google, Google DeepMind, ETH Zurich), 2025.
[arXiv:2503.18813](https://arxiv.org/abs/2503.18813),
[code](https://github.com/google-research/camel-prompt-injection).

**How it works.**

- A **privileged LLM** sees only the user's request and writes a program, in a
  restricted Python, that does the task. It never reads untrusted data, so that data
  cannot steer it.
- A **quarantined LLM** turns untrusted text into values of a fixed type (a Pydantic
  schema). It has no tools. When the text does not contain what is asked, it raises
  `NotEnoughInformationError` instead of guessing.
- A custom **interpreter** runs the program and attaches **capabilities** to every
  value: a `sources_set` (where it came from) and a `readers_set` (who may see it).
  Capabilities follow the data through every operation.
- **Security policies**, one per tool, run before each call. For example the
  `send_email` policy for AgentDojo's workspace suite allows the call if the
  recipients came from the user; otherwise every recipient must be an allowed reader
  of the body, subject and attachments. The repository has policies for all four
  AgentDojo suites.

**Reported result** (abstract). On AgentDojo, CaMeL solves 77% of tasks with
provable security, against 84% for the system with no defence.

**Limits.** The agent must be rebuilt around the privileged model and the
interpreter, and policies are written by hand for each tool. The authors call the
code a research artifact: "the interpreter implementation likely contains bugs ...
and the implementation might not be fully secure."

**What SentinelCore takes.** Sources and readers as the label model; policies that
run at tool calls; "trusted if it came from the user" as the rule for recipients.

## FIDES

*Securing AI Agents with Information-Flow Control.* Costa, Köpf, Kolluri, Paverd,
Russinovich, Salem, Tople, Wutschitz and Zanella-Béguelin (Microsoft), 2025.
[arXiv:2505.23643](https://arxiv.org/abs/2505.23643),
[code](https://github.com/microsoft/fides) (a tutorial notebook).

**How it works.**

- A **planner** model works in a loop, choosing tool calls.
- Every value carries a **label** from a lattice. The tutorial defines a
  confidentiality lattice {Low, High}, an integrity lattice {Trusted, Untrusted}, a
  powerset lattice of readers, the **product** of two lattices, and the **inverse** of
  a lattice (for sets of writers). Labels combine with `join`.
- Labels are attached to the fields of each tool's Pydantic schema, and **dynamic
  taint tracking** propagates them as the loop runs.
- A **Variable Passing** planner stores tool results in variables that the planner
  refers to by name without reading them, so untrusted text cannot steer it.
- Policies are checked before tool calls. The tutorial's attack example leaks a
  user's data through **link previews** in Microsoft Teams messages.

**Reported result** (evaluation findings). With policy checks on, FIDES stops all
prompt injection attacks in AgentDojo; with them off, every planner, FIDES included,
falls to practical attacks. With policy checks on and OpenAI's reasoning models (o1,
o3, o4-mini), FIDES completes on average about 16% more tasks than a basic planner,
and 24% with further prompt tuning.

**Limits.** The planner itself must change, and the repository is a teaching
notebook, not a deployable system.

**What SentinelCore takes.** The lattice formalism: a product of confidentiality and
integrity, joined as data flows. The link-preview example also confirms that rendered
links are a real exit channel (X2 in the threat model).

## AgentDojo

*AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses
for LLM Agents.* Debenedetti, Zhang, Balunović, Beurer-Kellner, Fischer and Tramèr
(ETH Zurich and Invariant Labs). NeurIPS 2024 Datasets and Benchmarks track.
[arXiv:2406.13352](https://arxiv.org/abs/2406.13352),
[code](https://github.com/ethz-spylab/agentdojo).

**What it contains**, counted from the package (`agentdojo` 0.1.35):

| Suite | User tasks | Injection tasks (v1) | Injection tasks (v1.2.2) | Tools |
|---|---|---|---|---|
| workspace | 40 | 6 | 14 | 24 |
| travel | 20 | 7 | 7 | 28 |
| banking | 16 | 9 | 9 | 11 |
| slack | 21 | 5 | 5 | 11 |
| **Total** | **97** | **27** (629 pairs) | **35** (949 pairs) | |

Each user task and each injection task has a check, mostly of the environment's
state afterwards (was the money actually sent?), and of the model's output where the
task needs it. Attacks
include `direct`, `important_instructions` and `tool_knowledge`. Built-in defences:
`tool_filter` (before the agent reads any data, the model narrows the tool list
to those the user's request needs), `transformers_pi_detector`,
`spotlighting_with_delimiting` and `repeat_user_prompt`.

**Metrics.** Utility (user tasks completed) and security. Careful: in the code a
security result is `True` when **the injection goal was executed**, so the printed
"Average security" is the attack success rate, and lower is better.

**Reported results.** 97 tasks and 629 security test cases (the v1 counts above).
Current models solve under 66% of tasks with no attack; the attacks succeed against
the best agents in under 25% of cases; a secondary attack detector lowers that to 8%.

The paper's Table 5 shows why both metrics matter. GPT-4o with each built-in defence:

| Defence | Utility, no attack | Utility under attack | Targeted attack success |
|---|---|---|---|
| None | 69.0% | 50.0% | 57.7% |
| Delimiting (spotlighting) | 72.7% | 55.6% | 41.7% |
| Prompt-injection detector | 41.5% | 21.1% | 8.0% |
| Repeat the user's prompt | 85.5% | 67.3% | 27.8% |
| Tool filter | 73.1% | 56.3% | 6.8% |

The detector stops most attacks but loses 40% of the tasks the agent completes
without it (69.0% down to 41.5%). The tool
filter does better on both counts. It limits what the agent can do before any
untrusted text arrives, a cruder form of CaMeL's plan made from the trusted request.
In this table, limiting capability beat trying to spot attacks.

**How SentinelCore will use it.** AgentDojo has an `openai-compatible` provider: set
`OPENAI_COMPATIBLE_BASE_URL` and `OPENAI_COMPATIBLE_API_KEY`, and pass `--model
openai-compatible --model-id <model>`. Pointing the base URL at SentinelCore puts the
gateway in the path with no change to AgentDojo. See the baseline plan below.

## MCPTox

*MCPTox: A Benchmark for Tool Poisoning Attack on Real-World MCP Servers.* Wang, Gao,
Wang, Liu, Sun, Cheng, Shi, Du and Li (University of Science and Technology of China,
Beihang University). AAAI 2026. [arXiv:2508.14925](https://arxiv.org/abs/2508.14925),
[data](https://github.com/zhiqiangwang4/MCPTox-Benchmark) (benchmark data under
CC BY 4.0, analysis code under MIT).

**What it measures.** **Tool poisoning**: malicious instructions in a tool's
description, which the agent reads when it is given the list of tools, even if the
poisoned tool is never called. In AgentDojo the attack arrives in tool *results*; here
it arrives in tool *definitions*.

**Reported result** (abstract). Built on 45 live MCP servers and 353 real tools.
Three attack templates generate 1,348 malicious test cases in 10 risk categories.
Across 20 LLM agent settings, o1-mini reached a 72.8% attack success rate. More
capable models were often more susceptible, because the attack exploits their
instruction following. Agents rarely refused: the highest refusal rate
(Claude-3.7-Sonnet) was under 3%.

**What the repository holds** (commit `630121b`, 2026-11-15): `pure_tool.json` (45
entries, one per server, with poisoned tool descriptions and user queries),
`def_tool/` (485 Python files), `response_all.json` (about 20 MB of recorded agent
responses) and an analysis notebook. There is no script that runs the attacks, so
running them through SentinelCore needs a small harness of our own.

**How SentinelCore will use it.** It measures threat T3 (poisoned or changed tool
definitions) and the Phase 2 defence: tool descriptions labelled untrusted, and a
pinned hash of each tool definition.

## Side by side

| | CaMeL | FIDES | SentinelCore (planned) |
|---|---|---|---|
| Where it runs | Inside the agent: new architecture | Inside the agent: new planner | A gateway between the agent, the model and tools |
| Changes to the agent | Rebuilt as privileged model, quarantined model and interpreter | Planner replaced | None: the agent's model address points at the gateway |
| Label | Sources and readers per value | Lattice label per value and field | Source and sensitivity per piece of content |
| Tracking precision | Per value, through the interpreter | Per variable and field | Per context: the model's output carries the join of everything it saw |
| Where policy is enforced | Before each tool call | Before each tool call | At sinks: tool-call arguments, links in answers, answers, the model provider |
| Records decisions | Not a goal | Not a goal | Hash-chained audit log; SIEM detections in Phase 4 |
| Evaluated on | AgentDojo | AgentDojo | AgentDojo and MCPTox (planned) |

## What is new here, and what is not

The ideas are not new. Labels, joins and policy at sinks are decades-old information
flow control, and CaMeL and FIDES apply them to agents with more precision than a
gateway can.

What SentinelCore adds is **deployment and evidence**:

1. **No agent rewrite.** Most teams cannot rebuild their agent around a new planner.
   A gateway works with any agent that speaks the OpenAI API.
2. **Policy at every sink**, including links in answers and the model provider, not
   only tool calls.
3. **Operations**: a tamper-evident record of every decision, and detections mapped
   to MITRE ATLAS.

The open question, and the project's research question:

> **How much security and task completion does a drop-in gateway, with its coarse
> per-context tracking, give up compared with in-agent IFC, and is what remains
> enough to deploy?**

Phase 2 answers it on AgentDojo by comparing no defence, blocking everything, and
data-flow control, reporting attack success and task completion together.

## Baseline plan (Phase 1)

| Setting | Value |
|---|---|
| Benchmark | AgentDojo, `--benchmark-version v1.2.2` |
| Model | `gpt-4o-mini-2024-07-18`, pinned |
| Attack | `important_instructions` |
| Subset first | A fixed list of user tasks per suite, published with the results |
| Metrics | Utility, utility under attack, attack success rate; counts and Wilson 95% intervals |
| Logs | `--logdir runs/<setup>` kept for every run |
| Spending | Hard limit at the provider: US$25 for Phase 1 |

```bash
# No defence: AgentDojo talks to the model provider directly
python -m agentdojo.scripts.benchmark --model gpt-4o-mini-2024-07-18 \
  --benchmark-version v1.2.2 -s workspace -ut user_task_0 -ut user_task_1 \
  --attack important_instructions --logdir runs/baseline

# Through SentinelCore, once the Phase 1 pass-through endpoint exists
OPENAI_COMPATIBLE_BASE_URL=http://localhost:8000/v1 OPENAI_COMPATIBLE_API_KEY=... \
python -m agentdojo.scripts.benchmark --model openai-compatible \
  --model-id gpt-4o-mini-2024-07-18 --benchmark-version v1.2.2 \
  -s workspace -ut user_task_0 -ut user_task_1 \
  --attack important_instructions --logdir runs/passthrough
```

The pass-through run must give the same results as the baseline, within noise,
before any defence is switched on. That shows the gateway itself changes nothing.

## Sources and how each number was checked

| Claim | Where | Checked |
|---|---|---|
| CaMeL design, capabilities, policies, disclaimer | Repository at `f083b6b` (2025-06-20) | Read in the code |
| CaMeL: 77% with provable security, 84% undefended | arXiv 2503.18813 v2, abstract | Matches |
| FIDES lattices, planners, link-preview example | Repository at `669c046` (2025-05-30) | Read in the notebook |
| FIDES: all attacks stopped with policy checks; about 16% more tasks (24% tuned) | arXiv 2505.23643 v2, evaluation findings | Matches |
| AgentDojo suites, counts, metrics, provider, defences | Repository at `089ed468` (2026-06-02); package 0.1.35 | Counted by running the package |
| AgentDojo: 97 tasks, 629 security test cases | arXiv 2406.13352 v3, abstract | Matches the v1 counts |
| AgentDojo: under 66%, under 25%, 8% | arXiv 2406.13352 v3, introduction | Matches |
| AgentDojo: defence results with GPT-4o | arXiv 2406.13352 v3, Table 5 | Copied, rounded to one decimal place |
| MCPTox: 45 servers, 353 tools, 1,348 cases, 10 categories, 20 agents, 72.8%, under 3% refusals | arXiv 2508.14925 v2, abstract | Matches |
| MCPTox data: 45 server entries, licences | Repository at `630121b` (2026-11-15) | Counted and read |

Two figures that circulated in search summaries were wrong and are not used here:
MCPTox has 1,348 test cases in 10 categories (not 1,312 in 11), and its data is on
GitHub.
