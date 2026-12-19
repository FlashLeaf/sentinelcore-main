# Build your own: the project path

The "Build it yourself" steps in each chapter add up to one project: **a mini
SentinelCore**, a notes service with an AI agent in front of it, protected by labels
and an egress policy, and measured. This page puts the steps in order, with the
tests that tell you each milestone is done.

Work in your own repository, one milestone per branch and pull request, exactly as
this project does. By the end you will have something you understand completely and
can show in an interview.

## Rules for the whole project

1. **Tests first.** Every milestone starts by writing its acceptance tests and
   watching them fail.
2. **Through the front door.** Security tests go through the HTTP API.
3. **Prove the attack.** Before adding a defence, write a test where the attack
   works. Then make it fail.
4. **Write down what you did not do.** Each milestone ends with a short "known gaps"
   list in your README.

## Suggested layout

```
mini-sentinel/
  notes/            # the app: api.py, db.py, auth.py, crypto.py, policy.py, audit.py
  agent/            # the toy agent: tools.py, model.py, run.py, labels.py
  migrations/       # Alembic
  tests/
  THREAT_MODEL.md
  README.md         # what it does, how to run it, results, known gaps
  pyproject.toml    # ruff and pytest settings
  requirements.in / requirements.txt
  .github/workflows/ci.yml
```

## Milestones

### 1. A notes API (chapter 3)

`POST /notes`, `GET /notes/{id}`, text from 1 to 500 characters, notes in a dictionary.

Done when: `test_create_and_read`, `test_empty_text_is_rejected`,
`test_unknown_note_is_404` pass.

### 2. A real database (chapter 4)

SQLAlchemy models, a `get_db` dependency, Alembic migrations, a search endpoint.

Done when: `test_note_survives_a_restart`, `test_search_cannot_be_injected` and a
model-drift test pass, and an old database file upgrades with its data kept.

### 3. Accounts (chapter 5)

Sign-up and login with bcrypt and JWT; the owner comes from the token; lockout.

Done when: `test_other_user_cannot_read_my_note` (403),
`test_tampered_token_is_rejected` (401), `test_alg_none_is_rejected` (401) and
`test_account_locks_after_five_failures` (429) pass, and no password is readable in
the database.

### 4. Encryption at rest (chapter 6)

AES-GCM with the owner as associated data, a key check at startup, and rotation that
cannot lose data.

Done when: `test_ciphertext_cannot_move_to_another_owner`,
`test_tampering_is_detected`, a wrong-key startup test, and a rotation test where the
key-file write fails after the commit, all pass, and no data is lost in that last one.

### 5. Policies and PII (chapter 7)

A validated policy file with TTL and masking rules; Indian PII detection (PAN, mobile
numbers) and cards with a Luhn check; unknown policy names rejected.

Done when: the detection tests, `test_card_needs_a_valid_luhn_checksum`,
`test_values_are_never_returned`, and a test that an unknown policy returns 400 pass,
and expired notes are deleted.

### 6. An audit log (chapter 8)

A hash chain, safe under concurrency, with an anchor file.

Done when: `test_editing_any_field_breaks_the_chain`,
`test_concurrent_appends_do_not_fork` (written before the fix, failing first) and
`test_rewrite_is_caught_by_the_anchor` pass.

### 7. A toy agent (chapter 9)

`read_inbox` and `send_email` tools, a scripted model that obeys instructions in what
it reads, and an agent loop.

Done when: `test_injection_exfiltrates_the_inbox` passes. Yes, the attack must work.

### 8. A threat model (chapter 10)

`THREAT_MODEL.md` with assets, entry points, exit channels and at least five threats,
each with STRIDE, ATLAS IDs you looked up, a control and a test.

Done when: every threat names a test that exists, or says plainly that none exists yet.

### 9. The data-flow firewall (chapter 11)

Labels (trusted or not, and who may read), joins, a running context label, and an
egress check at `send_email` that writes to the audit log.

Done when: `test_injected_forward_is_blocked`, `test_user_requested_send_is_allowed`
and `test_blocked_attempts_are_logged` pass, and milestone 7's test is updated to
expect the block.

### 10. Ship and measure (chapters 12 to 14)

CI with ruff, pytest and `pip-audit`; locked dependencies; one Sigma rule for a
blocked send, with a firing and a non-firing test event; a measurement table.

Done when: CI is green on `main`, and your README has a table like this, with real
numbers and Wilson intervals:

| Setup | Utility | Utility under attack | Attack success |
|---|---|---|---|
| No defence | 10/10 | ... | 5/5 |
| Block everything | ... | ... | 0/5 |
| Labels and egress policy | ... | ... | ... |

## Compare with SentinelCore

After each milestone, read the matching part of this repository and note one thing it
does better than yours and one thing yours does better. Some of yours should be
better: milestone 4 ties each ciphertext to its owner, which SentinelCore does not do
yet (chapter 6), and milestone 6 adds the anchor SentinelCore plans for Phase 4.

## Going further

- Replace the scripted model with a real one through an OpenAI-compatible API (set a
  spending limit first) and rerun milestone 10.
- Put a real MCP server behind your gateway and pin a hash of each tool definition.
- Deploy with Terraform (chapter 13), then `terraform destroy`.
