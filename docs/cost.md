# Cost

The only paid service SentinelCore uses today is a model API for benchmark runs
(Phase 2, step 6). The cost gate makes that spend a declared, priced and approved
number before any run starts. The idea, and the shape of the files, come from the
cost gate in [Clouds Against Humanity](https://github.com/ChiefGyk3D/clouds-against-humanity)
(`scripts/cost_check.py` there, for DigitalOcean droplets); the code here is written
for model runs.

| File | Holds |
|---|---|
| [`cost/planned.json`](cost/planned.json) | Every paid run: suite, tasks, arms, model and tokens per episode, with how the tokens were measured |
| [`cost/prices.json`](cost/prices.json) | The price of each model and provider, with where and when it was read |
| [`cost/budget.json`](cost/budget.json) | One entry per roadmap phase: a ceiling, the approved amount, the reason and the date. `hard_max` caps every ceiling |
| [`../scripts/cost_check.py`](../scripts/cost_check.py) | The gate; `scripts/ci_cost_gate.sh` is how CI runs it |

## Today

| Run | Episodes | Planned |
|---|---|---|
| `pilot-banking`: 1 user task, 1 injection, 4 arms | 8 | $0.01 |
| `compare-banking`: 16 user tasks, 9 injections, 4 arms | 612 | $0.92 |
| **Phase 2** | | **$0.93** of $1.00 approved, ceiling $5.00 |

The model is `openai/gpt-oss-120b` on OpenRouter, pinned to Crusoe at $0.05 per
million input tokens and $0.25 per million output tokens, read from OpenRouter's
endpoints API on 2026-12-28.

**The token figures are an estimate, not a measurement.** The saved Groq banking runs
of 2026-12-27 have no usage numbers, so they were counted from the saved messages
(the tool schemas plus the conversation so far at each model call, at 4 characters
per token): the largest episode was about 7,300 input and 350 visible output tokens.
gpt-oss also bills reasoning tokens that are never saved, so the plan uses 10,000
input and 4,000 output per episode. The pilot measures the real numbers; update
`planned.json` from it before the full run.

**The figures in `budget.json` were approved by Nayan on 2026-12-28**, and each
`reason` records it. A later change to an approved figure is a new pull request whose
`reason` records the new decision and its date.

An episode is one AgentDojo conversation. A run with injections plays every user
task under every injection, plus each injection task on its own, in every arm:
`arms × (user_tasks × injection_tasks + injection_tasks)`.

## What the gate checks

On every push:

1. Every run's model and provider has a price; anything without one is refused by name.
2. Every price has a source and a retrieval date, and every token figure a basis.
3. No phase plans more than its `approved` amount, no `approved` is above its
   `ceiling`, and no `ceiling` is above `hard_max`.
4. Phases run done, then exactly one current, then planned. No run is planned in a
   finished phase.
5. Unknown fields and kinds are errors, so a typo cannot silently drop a cost.
6. Any Terraform or OpenTofu file (`*.tf`, `*.tofu`) fails the gate, because it
   cannot price infrastructure yet. Phase 3 must add AWS kinds and prices first.

On a pull request, against the base branch's `budget.json`:

7. A finished phase cannot be edited or reopened, and `current_phase` cannot move
   backwards.
8. Raising `hard_max` needs a new `hard_max_reason`.
9. Every raised `approved`, `ceiling` or `hard_max` is printed as `RAISED`, so the
   reviewer sees it.

Run it yourself:

```bash
python -I scripts/cost_check.py
```

## Adding a paid run

1. Add the run to `planned.json`, with the basis for its token numbers.
2. If the model is new, add its price to `prices.json` with the source and the date
   you read it.
3. If the phase total goes over `approved`, raise `approved` in `budget.json` and
   write why in `reason`. That diff is the approval, reviewed like code.

## What the gate cannot do

- **It does not stop a script from spending.** It checks the plan; a person can still
  run the benchmark with other arguments. The backstop is the credit limit on the
  OpenRouter key: set it no higher than the current phase's `approved` amount (today
  $1.00), not its ceiling, so the key stops before spending passes what was approved.
  [runbooks/benchmark.md](runbooks/benchmark.md) has the steps.
- **It trusts the token estimate.** A model that thinks for longer than planned costs
  more. The pilot exists to measure it before the full run.
- **It does not read the provider's bill.** Compare the OpenRouter activity page with
  `planned.json` after each run, and write down what was really spent.
- **Prices change.** Each price is dated; read it again before a run.
