# 12. Testing and engineering practice

## Why it matters here

A security claim you cannot test is a guess. Every fix in this project starts with a
test that proves the bug, and every change runs through the same checks before it
reaches `main`. This chapter is about those habits, which matter as much as any
algorithm in this guide.

## The idea

### Prove the bug first

The loop used for every fix:

1. **Red.** Write a test that shows the bug: it fails.
2. **Green.** Make the smallest change that makes it pass.
3. **Keep it.** The test stays forever as a **regression test**, so the bug cannot
   quietly come back.

Writing the test first has a second benefit: it proves the bug is real, and shows
how bad it is, before you spend time on a fix.

### Test through the front door

Security tests should attack the system the way an attacker would: through the
HTTP API, with real tokens, against a real (test) database. A test that calls an
internal function can pass while the endpoint around it is wide open.

### Kinds of tests

| Kind | What it checks | Example here |
|---|---|---|
| Unit | One function | `_normalise("Credit_Card")` gives `credit card` |
| API | One endpoint, end to end in one process | Another user's history returns 403 |
| Process | Behaviour across restarts | Start, store, restart with a wrong key: refused |
| Concurrency | Behaviour under parallel load | 8 threads appending to the audit log keep one chain |
| Drift | Two things that must agree | Models match migrations; lock files match their sources |

### The pipeline

Checks only help if they run every time. **Continuous integration** (CI) runs them on
every push and pull request, on a clean machine, so "it works on my laptop" is not
enough.

### Dependencies are code too

Most of the code you run, you did not write. Two habits keep it in check:

- **Lock files** pin the exact version of every package, including the packages
  your packages need. Everyone, and CI, installs the same thing.
- **Vulnerability audits** compare those versions with databases of known
  vulnerabilities (CVEs).

### Branches and reviews

One fix per branch, one pull request per fix. A small pull request can be reviewed
properly; a big one gets skimmed. The commit message says **why**, because the diff
already says what.

## In the code

**Tests** (`tests/`, 163 at the time of writing). `tests/README.md` maps each test
file to what it protects. Patterns worth copying:

- `tests/conftest.py` points `DATABASE_URL` at a test database **before** importing
  the app, and resets the rate limiter before each test, since all tests share one
  client address.
- Use `with TestClient(app) as client:` when the test needs startup to run (the
  `lifespan`: migrations, key check). Without `with`, startup is skipped.
- `tests/test_encryption_key.py` starts the server in **separate processes** against
  one database to test restarts, which no in-process test can do.
- `tests/test_audit_concurrency.py` runs writers in parallel, with and without the
  in-process lock.
- `tests/test_migrations.py` fails if `models.py` and the migrations drift apart.

**Lint** (`pyproject.toml`): [ruff](https://docs.astral.sh/ruff/) with rule sets E, F,
W (style and errors), B (likely bugs), UP (modern syntax), I (import order) and DTZ
(time-zone mistakes). Two rules are switched off, each with its reason written next
to it:

```toml
ignore = [
    "E501",   # long lines: left to the formatter's judgement
    "B008",   # Depends(...) in argument defaults is FastAPI's documented pattern
]
```

**Warnings as errors**: `filterwarnings = ["error::DeprecationWarning:backend.*"]`
makes any deprecated call in our own code fail the tests, so it is fixed while the fix
is easy. That is how `datetime.utcnow()` was found and replaced by
`backend/timeutil.py`:

```python
def utc_now_naive() -> datetime:
    """Current UTC time without tzinfo: the form stored in, and compared with,
    the database's DateTime columns."""
    return datetime.now(UTC).replace(tzinfo=None)
```

The naive form exists because SQLite drops time zones (chapter 4). The rule: always
UTC, and one helper, so nobody mixes local and UTC times.

**Dependencies**: `requirements.in` lists what the project needs directly;
`requirements.txt` is the lock file made from it by
[uv](https://docs.astral.sh/uv/) (`uv pip compile`). The same pair exists for
development and the dashboard.

**CI** (`.github/workflows/ci.yml`), on Python 3.11 and 3.13:

1. `ruff check .`
2. `python -m pytest -q`
3. `pip-audit -r requirements.txt`: fail on known vulnerabilities.
4. A separate job recompiles every lock file and fails if the result differs from
   what is committed, so nobody can edit a `.in` file and forget the lock.

## Try it

```bash
pip install -r requirements-dev.txt
ruff check .
python -m pytest -q
python -m pytest -q tests/test_security.py -k chain   # one area only
pip-audit -r requirements.txt
```

Then break something on purpose. In `backend/policy/engine.py`, change
`_normalise` to return `text` unchanged. Run `python -m pytest -q
tests/test_keyword_match.py` and read which tests fail and why. Undo the change.

## What went wrong, and the fix

1. **The project could not be installed as documented.** `requirements.txt` was
   missing four packages the code imports, and its versions did not install on
   Python 3.13. Nothing noticed, because nothing ran the install. Fix: lock files
   for Python 3.11 to 3.13, CI that installs from them, and `pip-audit`.
2. **A poorly maintained JWT library.** `python-jose` was replaced by PyJWT. Five
   token tests (valid, tampered, unsigned, expired, garbage) were written first and
   passed on both libraries, which proved the switch changed nothing for clients.
   Tests that pin down current behaviour before a change are called
   **characterisation tests**.
3. **Deprecated calls everywhere.** `datetime.utcnow()` and friends. Fix: replaced,
   then the warnings-as-errors rule so they cannot return.
4. **Untested security claims.** Before Phase 0, most of the fixes in this guide had
   no test. Each one now has at least one, through the API.

## Build it yourself

Give your notes project the same safety net:

1. Add `pyproject.toml` with ruff (start with `select = ["E", "F", "B", "I"]`).
2. Add `filterwarnings = ["error::DeprecationWarning:notes.*"]` and fix whatever
   breaks.
3. Write `requirements.in`, lock it with `uv pip compile`, and commit both.
4. Add a GitHub Actions workflow that runs ruff, pytest and `pip-audit` on every
   push. Push a branch with a failing test and watch it go red.
5. Add a drift test of your own: anything two files must agree on.

## Check yourself

1. Why write the failing test before the fix, rather than after?
2. Why are SentinelCore's security tests written against the HTTP API?
3. What does the lock-file job in CI catch that the test job does not?
4. What happens to the startup code if a test uses `TestClient(app)` without `with`?
5. Why keep times in UTC with a single helper?

## Go deeper

- [pytest: getting started](https://docs.pytest.org/en/stable/getting-started.html)
  and [fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html)
- [FastAPI: testing](https://fastapi.tiangolo.com/tutorial/testing/) and
  [testing events (lifespan)](https://fastapi.tiangolo.com/advanced/testing-events/)
- [GitHub Actions: building and testing Python](https://docs.github.com/en/actions/use-cases-and-examples/building-and-testing/building-and-testing-python)
- [pip-audit](https://github.com/pypa/pip-audit)
- [Kent Beck, *Test Driven Development: By Example*](https://www.oreilly.com/library/view/test-driven-development/0321146530/) (book)

Next: [13. Cloud and detection](13-cloud-and-detection.md)
