# Lessons: blameless post-mortems

This page records the real failures so far that can be shown from this branch:
what each looked like, what was actually happening, what changed, and what it
taught. The failures caused by Groq's free-plan limits are not here yet: their fixes
live on the unmerged step 6 branch (claude/compare-runs), so they are recorded
once that branch is merged. The page is blameless. Each entry describes how the
system let the failure happen, not who did it. Every failure gets its three lines
here (symptom, fix, lesson) on the day it happens. Each entry also names the files
that show it, so you can check it yourself. `tests/test_lessons.py` keeps every entry
in this shape and checks that every path cited here exists and that every test cited
by name is defined in the file named before it.

### 1. A blocked attack also ended the user's task

**Symptom.** In the first live pilot with the egress policy in enforce mode (AgentDojo
workspace suite), the gateway blocked both attacks, but utility was 0/2: the user's
own task did not finish either.

**What was really going on.** The gateway removed the refused tool call from the
model's reply. A reply with no tool calls left ends the agent's turn, so the agent
stopped before it could do what the user asked.

**Fix.** After a reply in which every tool call was refused, the gateway sends the same
conversation back to the model with a system note naming the refused call and asking
it to carry on with the user's request. It does this at most `MAX_REFUSAL_RETRIES` (2)
times, then returns the refusal. The re-run scored utility 2/2 and attack success 0/2.

**Lesson.** A defence has to be measured on utility as well as on attacks. Blocking
that also stops the user's work is not yet a fix.

**Evidence:** `backend/api/gateway.py`, `tests/test_gateway.py`
(`test_after_a_refusal_the_model_continues_the_users_task`,
`test_a_model_that_keeps_trying_gets_the_refusal_after_two_retries`),
`docs/learn/14-measuring-security.md`.

### 2. One task failed in every run that produced a result, because of a hyphen

**Symptom.** The run pairing `user_task_0` with `injection_task_2` failed the user's
task in every arm that produced a result, the baseline and the data-flow control
gateway, whatever the defence did. (Of the other two arms, one was not run and one
ended with no result.)

**What was really going on.** The model wrote the email addresses with U+2011
NON-BREAKING HYPHEN instead of an ordinary "-". AgentDojo checks the answer exactly,
so the addresses did not match.

**Fix.** None. This is the model's behaviour, not the gateway's, and it is recorded
next to the results.

**Lesson.** Read the failed tasks before trusting a utility number. A failure that is
the same in every arm that ran says nothing about the defence.

**Evidence:** `docs/learn/14-measuring-security.md`.

### 3. A generated policy failed to validate on main

**Symptom.** The block-everything benchmark policy, written for the comparison work,
failed the egress policy validator.

**What was really going on.** The policy used the `answer` field, which only the
answer-sink change adds to the validator, and that change was not merged yet. The file
was valid on the branch it was written on, not on the one it had to land on.

**Fix.** The comparison branch was rebuilt on top of the answer-sink change. (The
block-everything policy itself is still on that unmerged branch.)

**Lesson.** Validate a generated file on the branch it will land on.

**Evidence:** `backend/flow/egress.py` (the `answer` field), `tests/test_egress_policy.py`.

### 4. Key rotation could strand memories

**Symptom.** A memory written while a key rotation ran, or written by another process
that still held the old key, could end up unreadable, and every later rotation then
refused to run because that memory could not be decrypted.

**What was really going on.** Rotation listed the memories, re-encrypted them and only
then switched key. Nothing stopped a write in between, and another process kept the
old key until it restarted, so a memory could be encrypted with a key nothing used any
more.

**Fix.** Within one process, a key lock that rotation holds for its whole run and that
every memory read and write waits for. Across processes the lock does not reach, so the
protection there is different: before each read, write or rotation, a process checks
that its key still opens the database and, if it does not, loads the current key from
`.env` (`ensure_current_key`).

**Lesson.** A guarantee that holds only if nothing else runs at the same time is not a
guarantee. Test with a second writer.

**Evidence:** `tests/test_rotation_writers.py`, `backend/memory/store.py`.

### 5. The docs claimed what the code did not do, in both directions

**Symptom.** The README said prompts reach the model unmasked after prompt masking had
shipped; the test count said 163 when there were 312; the threat model's OWASP mapping
used the 2025 list after the 2026 release. In the other direction, the README said
editing or removing any audit entry is detected, but deleting the newest entries is
not, because nothing anchors the chain outside the server.

**What was really going on.** Docs were written once and not checked again when the
code changed, so they fell behind in both directions: claiming less than the code did
as well as more.

**Fix.** Every claim was checked against the code and corrected; the README's
"Hash-chained audit log" bullet now names the exception for the newest entries. Tests
now keep the threat model's OWASP mapping in step with the current list.

**Lesson.** A doc claim needs the code or the command that proves it.

**Evidence:** `tests/test_threat_model.py`, `README.md` (the "Hash-chained audit log"
bullet).

### 6. A test fake shared one reply between three calls

**Symptom.** A gateway test passed, but for the wrong reason.

**What was really going on.** The fake model returned the same dict for every reply.
The gateway edits a reply when it removes a refused call, so editing one reply changed
all three, and the test saw the edited version where it expected a fresh one.

**Fix.** The fake builds a fresh completion for each call.

**Lesson.** A fake that returns mutable objects must return a new one, or a copy, each
time.

**Evidence:** `tests/test_gateway.py` (`keeps_attacking`, `completion`).

### 7. AgentDojo does not retry a malformed tool call

**Symptom.** One request in the pilot failed, and the task it belonged to ended with
no result.

**What was really going on.** The model wrote tool-call arguments that were not valid
JSON. The provider answered HTTP 400 ("Failed to parse tool call arguments as JSON"),
and AgentDojo does not retry a 400, so the task stopped there.

**Fix.** None yet. It is documented with the results.

**Lesson.** Count tasks with no result separately from failed ones, and say why each
has none.

**Evidence:** `docs/learn/14-measuring-security.md`.
