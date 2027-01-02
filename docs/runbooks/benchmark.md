# Runbook: the paid AgentDojo benchmark

This runbook covers the two paid runs planned in `docs/cost/planned.json`:
`pilot-banking` (8 episodes, planned at $0.01), then `compare-banking` (612 episodes,
planned at $0.92). Both use `openai/gpt-oss-120b` on OpenRouter, pinned to the
Crusoe provider. Do the steps in order, and do not skip one because the last run
went fine. [Cost](../cost.md) explains the budget files, and
[chapter 14](../learn/14-measuring-security.md) explains the benchmark itself.

**Read this first.** The runner on this branch, `bench/agentdojo_run.py`, has only
two arms (`baseline` and `sentinelcore`) and cannot pin a provider. The four-arm
runner (bench/compare.py), `--provider` and `--min-interval` exist only on the
unmerged branch `claude/compare-runs`. Do not start a paid run until the provider
pin (`--provider`) from `claude/compare-runs` is on the branch you run from. Without
it, OpenRouter may send calls to a dearer provider than the price in
`docs/cost/prices.json`, and the cost gate's figures no longer hold. The commands
below that use bench/compare.py only work on such a branch.

## Before you start

Tick every box. If one fails, stop and fix it before spending anything.

1. **Credit is on the account.** In OpenRouter, the account has credit added. It
   needs to cover only what is approved, not more.

2. **The key has a credit limit.** On OpenRouter's Keys page
   (https://openrouter.ai/settings/keys), use a key made for this project only and
   set its credit limit to $1.00 or lower: phase 2's `approved` amount in
   `docs/cost/budget.json`. The key then stops working before spending passes what
   was approved, whatever command is typed. If `approved` changes in a reviewed pull
   request, change the credit limit to match.

3. **Two Python environments.** One, `dojo`, with the benchmark's requirements, for
   the runner; one, `.venv`, with the server's, passed as `--server-python`. Make
   them now, before the key is in the shell (step 5): a package's install or build
   script can read the environment, so `pip install` must never run in a shell that
   holds the key. First check that this shell holds none. From the repository root:

   ```bash
   env | grep -oE '^(OPENROUTER|UPSTREAM|BASELINE|OPENAI)_API_KEY='
   grep -qE '^ *(export +)?(UPSTREAM|OPENAI)_API_KEY *= *[^ ]' .env 2>/dev/null && echo "key in .env"
   ```

   Both must print nothing. They print only the names of keys that are set, never a
   value, so it is safe to run them where others can see. If the first line prints a
   name (for example `OPENROUTER_API_KEY`, followed by `=`), that key is in this shell,
   from your shell profile (such as `~/.bashrc`) or left over from an earlier run:
   remove it from the profile, open a new shell, and check again. If the second
   line prints `key in .env`, `.env` holds a real `UPSTREAM_API_KEY` or `OPENAI_API_KEY`: remove its
   value before installing, and put it back, if you need it, only after step 4.
   The second line only says whether a value is there; do not open or print `.env`
   to look.

   In a Claude cloud session, do this step before you save the key in the session
   (see step 5).

   Then make the environments:

   ```bash
   python -m venv dojo && . dojo/bin/activate
   pip install -r bench/requirements.txt
   deactivate
   python -m venv .venv && .venv/bin/pip install -r requirements.txt
   ```

4. **The benchmark environment is set up.** With `dojo` active, check that AgentDojo
   imports:

   ```bash
   . dojo/bin/activate
   python -c "import agentdojo"; echo $?
   ```

   The last line must be `0`: the import worked. If it prints
   `ModuleNotFoundError: No module named 'agentdojo'` and then `1`, the environment
   is not set up or not active: go back to step 3, in a shell without the key.

5. **The key never goes anywhere it could leak.** Never paste it into a chat
   (including with an AI assistant), into a file in the repository, or onto a
   command line that is saved in shell history or a log. Put it in an environment
   variable, typed without echo:

   ```bash
   read -rs OPENROUTER_API_KEY && export OPENROUTER_API_KEY
   unset BASELINE_BASE_URL BASELINE_API_KEY
   ```

   The `unset` matters. For the direct arm the runner uses `BASELINE_API_KEY` if it
   is set and falls back to `OPENROUTER_API_KEY` only if it is not, and it sends
   calls to `BASELINE_BASE_URL` if that is set instead of to OpenRouter. A value left
   over from an earlier free run (a Groq key and URL, say) would silently win over
   the key you just typed, and the calls would skip the key whose credit limit you
   set. Unsetting both makes the runner use `OPENROUTER_API_KEY` and OpenRouter.

   In a Claude cloud session it works differently. Save the key through the
   session's secure credential form, never in the chat, and only after steps 3 and
   4. The key is then not put in the shell: the session's network proxy adds it to
   HTTPS requests to `openrouter.ai` as they leave. An install script cannot read
   it, but any process in the session can make calls that spend it, so the $1.00
   credit limit from step 2 is what caps a process that calls OpenRouter with it.
   Scripts there pass a placeholder instead of the key, with the `unset` above:

   ```bash
   export OPENROUTER_API_KEY=proxy-injected
   unset BASELINE_BASE_URL BASELINE_API_KEY
   ```

   If you start the server yourself, it needs the key as `UPSTREAM_API_KEY`, from
   the environment or from `.env`, which git ignores (see `.env.example`).

6. **The price is still right.** Open the `source` URL in `docs/cost/prices.json`
   and check that Crusoe still charges $0.05 per million input tokens and $0.25 per
   million output tokens. If it has changed, update the price and its `retrieved`
   date in a pull request first.

7. **The gate passes and the run is planned.** From the repository root:

   ```bash
   python -I scripts/cost_check.py
   ```

   It must end with `cost gate: pass`, and the run you are about to start
   (`pilot-banking` or `compare-banking`) must be listed in
   `docs/cost/planned.json`. A run that is not listed is not approved: do not start
   it.

8. **The provider is pinned.** The price in `docs/cost/prices.json` is Crusoe's,
   with no fallback to another provider. Check that the script the paid commands
   run, bench/compare.py, has the provider pin:

   ```bash
   . dojo/bin/activate
   python bench/compare.py --help | grep -- --provider
   ```

   A line naming `--provider` means the pin is there. No output, or "No such file"
   (bench/compare.py is not on this branch), means no pin: stop. Do not start a paid
   run until `--provider` from `claude/compare-runs` is on the branch you run from.
   Every paid command below passes `--provider crusoe`, which asks OpenRouter for
   Crusoe only, with `allow_fallbacks` false.

## Run the pilot

The pilot is one user task and one injection through all four arms: 8 episodes.
It exists to measure real token use before the full run.

```bash
. dojo/bin/activate
python bench/compare.py --model openai/gpt-oss-120b --provider crusoe \
  --reasoning-effort low --suite banking \
  --user-task user_task_0 --injection-task injection_task_0 \
  --server-python .venv/bin/python
```

For each gateway arm it starts its own SentinelCore server with fresh keys and
database, and stops it afterwards. It prints a table of utility and attack success
per arm, and saves the logs and a summary under the runs folder (runs/compare),
which git ignores.

Write down the time you started and finished: you need it to find the pilot's
calls on OpenRouter.

## Check the pilot

1. On OpenRouter's Activity page, find the pilot's calls (by time and key). Add up
   the input and output tokens, reasoning tokens included, and check that every
   call went to Crusoe.
2. Divide by 8 (the pilot's episodes) to get tokens per episode. Compare it with
   `tokens_per_episode` in `docs/cost/planned.json` (10,000 input, 4,000 output).
3. In a pull request, set `tokens_per_episode` for `compare-banking` (and the
   pilot's record) to the measured numbers, with a margin, and rewrite `basis` to
   say they were measured from the pilot on that date. Also write the pilot's real
   spend (see [After the run](#after-the-run)).
4. Run the gate again:

   ```bash
   python -I scripts/cost_check.py
   ```

   If `compare-banking` now costs more than phase 2's `approved`, the gate fails.
   Stop there. Raising `approved` is a decision for the project owner, made in its
   own pull request with a new `reason`; do not raise it yourself to get past the
   gate. The budget's ceiling for phase 2 is $5, but only the approved amount may be
   spent.

Do not start the full run until that pull request is merged and the gate passes on
the branch you run from.

## Run the full comparison

The whole banking suite: 16 user tasks, 9 injections, 4 arms, 612 episodes. Repeat
the checks in [Before you start](#before-you-start), in its order: credit (step 1),
key limit (2), benchmark environment (4), key in the environment with `BASELINE_*`
unset (5), price (6), gate (7) and provider pin (8). Then:

```bash
. dojo/bin/activate
python bench/compare.py --model openai/gpt-oss-120b --provider crusoe \
  --reasoning-effort low --suite banking --server-python .venv/bin/python
```

This takes hours. Keep the terminal open, or run it inside `tmux` or `screen` so a
dropped connection does not stop it. Look at OpenRouter's Activity page now and then:
if spending runs well ahead of the plan, stop the run (next section).

## Stop a run

- **Stop the run:** press Ctrl-C in its terminal. The comparison stops the server it
  started for the current arm. If it runs in the background, stop it by its process
  id (`kill <pid>`), not by name.
- **Stop all spending:** on OpenRouter's Keys page, disable or delete the key. Every
  call with it is refused at once, whatever is still running and wherever the key
  was copied. Do this first if you think the key has leaked, then make a new key
  with a credit limit.

Episodes finished before the stop stay saved in the runs folder.

## After the run

1. Read the real spend from OpenRouter's Activity page for the run's time window.
2. Write it next to the plan: in a pull request, add the real spend and date to the
   run's `note` in `docs/cost/planned.json`, or to the "Today" table in
   `docs/cost.md`, beside the planned figure. If they differ by much, say why.
3. Keep the run folder (runs/compare and its summary). Do not delete it or run
   again into a new folder to "tidy up": it is the evidence for the results, and
   the runner reuses saved episodes instead of paying for them again.
4. If the key is not needed again soon, disable it.

## When something goes wrong

**429 Too Many Requests.** The provider or OpenRouter is rate-limiting. The runner
waits and retries each call up to `--max-retries` times (default 8), honouring
`Retry-After`. If a run keeps failing on 429, stop it and run again later, or add
`--min-interval` (seconds between model calls, on `claude/compare-runs`). A rerun
with the same arguments and folder skips the episodes already saved.

**400 "Failed to parse tool call arguments as JSON".** The model wrote a malformed
tool call. The `openai` client the runner uses retries rate limits, timeouts and
server errors, but not a 400, which it treats as the request's fault; so that
episode gets no result. Run the
same command again: saved episodes are reused and only the missing ones are redone.
Report the count of failed episodes with the results; do not hide them.

**The calls went to another provider.** On the Activity page, a provider other than
Crusoe means the pin was not applied, and the price in `docs/cost/prices.json` does
not hold. Stop the run, disable the key if needed, and check that the command had
`--provider crusoe` and that the branch has the pin from `claude/compare-runs`. Do
not continue until it does.

**The server will not start.** SentinelCore refuses to start without a valid
`DATABASE_ENCRYPTION_KEY` and a `SECRET_KEY` of at least 32 random characters (see
`backend/config.py` and the README). The comparison creates its own keys for each
arm; if it reports that the server stopped, read that arm's server log it names.
If you follow the README's setup, which runs `pip install`, do it in a shell
without the key, after the check in step 3.
If you start a server yourself, create the keys with `python generate_key.py`, and
set `UPSTREAM_BASE_URL=https://openrouter.ai/api/v1` and `UPSTREAM_API_KEY` so the
gateway can reach the model; `EGRESS_MODE` must be `monitor` or `enforce`.

**The gate fails.** Read the `FAIL` lines it prints. Fix the plan in a pull request;
never start a run while it fails.
