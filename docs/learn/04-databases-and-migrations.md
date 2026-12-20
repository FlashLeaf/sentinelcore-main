# 4. Databases and migrations

## Why it matters here

SentinelCore keeps three things that must survive a restart: user accounts, the
encrypted memories, and the audit log. All of them live in a SQL database. The
database is also something an attacker wants, so you need to know what is in it,
what is encrypted, and how its shape (the *schema*) changes without losing data.

## The idea

### Tables, rows and keys

A relational database stores **tables**. Each table has **columns** (with a type)
and **rows** (the records). A few column options do a lot of the work:

| Option | What it does | Example here |
|---|---|---|
| Primary key | Identifies a row; unique and never empty | `id` on every table |
| `nullable=False` | The value is required | `users.hashed_password` |
| `unique=True` | No two rows may share the value | `users.user_id` |
| Index | Makes lookups by that column fast | `memories.user_id` |
| Server default | The database fills the value in | `created_at` = now |

A **unique** constraint is not only about data quality: the database enforces it
even when two requests race each other. Chapter 8 relies on that to stop the audit
log from forking.

### Transactions

A **transaction** groups changes so they all happen or none do. In SQLAlchemy you
add changes to a session and call `commit()`; if something fails first, nothing
is written. Remember this when you read key rotation in chapter 6: what happens
*between* a commit and the next step is where bugs hide.

### The ORM

An **ORM** (object-relational mapper) lets you work with rows as Python objects.
[SQLAlchemy](https://www.sqlalchemy.org/) is the ORM here. You describe a table as
a class, and queries as Python:

```python
db.query(Memory).filter(Memory.user_id == user_id).all()
```

SQLAlchemy turns this into SQL with **bound parameters**: the value of `user_id`
is sent separately from the SQL text, so it can never change the query's meaning.
That is the standard defence against **SQL injection**. Compare:

```python
# Vulnerable: the input becomes part of the SQL
db.execute(text(f"SELECT * FROM memories WHERE user_id = '{user_id}'"))

# Safe: the input is a parameter
db.execute(text("SELECT * FROM memories WHERE user_id = :uid"), {"uid": user_id})
```

With the first version, a `user_id` of `x' OR '1'='1` returns every user's rows.

### Migrations

The schema changes as the project grows: a new column, a new index. The
database on a user's machine was built from the *old* schema, so you need a
repeatable way to move it forward. That is a **migration**: a small script with
an `upgrade()` (old to new) and a `downgrade()` (new to old). [Alembic](https://alembic.sqlalchemy.org/)
numbers the scripts in a chain and records the current one in a table called
`alembic_version`. "Upgrade to head" means "run every script after the one this
database is on".

Why not let SQLAlchemy create the tables? `Base.metadata.create_all()` creates
tables that are **missing**, but never changes tables that exist. A new unique
index would reach new databases and silently skip every existing one.

### SQLite and PostgreSQL

The default database is SQLite: one file (`sentinelcore.db`), no server to run.
PostgreSQL is a real database server, used for production. Two differences
matter here:

- SQLite cannot change most things about an existing table in place. Alembic's
  *batch mode* works around it by copying the table.
- SQLite does not keep time zones. A value saved as `12:00+00:00` comes back as
  `12:00`. The code therefore compares times as UTC without a time zone (chapter 12
  explains `backend/timeutil.py`).

## In the code

**The connection** (`backend/database.py`):

```python
engine = create_engine(settings.database_url, pool_pre_ping=True, echo=settings.debug)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

`get_db` is a FastAPI dependency (chapter 3). Each request gets its own session,
and the `finally` closes it even if the request fails. `pool_pre_ping` tests a
connection before use, because PostgreSQL closes idle ones.

**The tables** (`backend/models.py`):

| Table | Holds | Sensitive columns |
|---|---|---|
| `users` | Accounts and roles | `hashed_password` (a bcrypt hash, chapter 5), `role` |
| `memories` | What the assistant remembers | `content_encrypted`: AES-256-GCM bytes, never plain text (chapter 6) |
| `audit_logs` | A record of every decision | `prompt`, `response` (stored with PII masked, chapter 7), `log_hash`, `prev_hash` (chapter 8) |
| `encryption_key_check` | One encrypted known value | Lets startup detect a wrong key (chapter 6) |

A memory knows when it expires:

```python
def is_expired(self) -> bool:
    if self.created_at is None:
        return False
    expiry_time = self.created_at.replace(tzinfo=None) + timedelta(hours=self.ttl_hours)
    return utc_now_naive() > expiry_time
```

**The migrations** (`backend/migrations/`):

- `__init__.py` has `upgrade_to_head(url)`. `init_db()` calls it when the server
  starts, so the database is always on the latest schema.
- `versions/0001_baseline.py` is the schema as it was before migrations existed.
  Each table is created only if it is missing, so an old database made by
  `create_all()` upgrades in place without manual steps:

  ```python
  def _missing(table):
      return table not in sa.inspect(op.get_bind()).get_table_names()
  ```

- `versions/0002_audit_prev_hash_unique.py` adds the unique index that stops the
  audit log from forking. It first checks whether the log is *already* forked,
  and refuses with instructions rather than failing halfway or deleting data:

  ```python
  if forks:
      raise RuntimeError(f"The audit log is forked: {len(forks)} entries share a predecessor ...")
  op.create_index("ix_audit_logs_prev_hash", "audit_logs", ["prev_hash"], unique=True)
  ```

**The safety net** (`tests/test_migrations.py`) builds a database from the
migrations and compares it with the models. If someone edits `models.py` and
forgets a migration, the test fails:

```python
diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
assert diff == [], f"models and migrations differ; add a migration: {diff}"
```

## Try it

With the server running (chapter 2), store one memory, since the demo deletes its
own at the end:

```bash
curl -s -X POST localhost:8000/auth/register -H 'content-type: application/json' \
     -d '{"user_id":"bob_db","password":"bob-password-1"}'
TOKEN=$(curl -s -X POST localhost:8000/auth/token -d 'username=bob_db&password=bob-password-1' \
        | python -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s -X POST localhost:8000/store_memory -H "Authorization: Bearer $TOKEN" \
     -H 'content-type: application/json' -d '{"content":"My locker code is 4512"}'
```

Then look inside the database with Python's built-in `sqlite3` module:

```bash
python - <<'EOF'
import sqlite3
db = sqlite3.connect("sentinelcore.db")
print(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall())
print(db.execute("SELECT version_num FROM alembic_version").fetchall())
print(db.execute("SELECT user_id, role, substr(hashed_password, 1, 7) FROM users").fetchall())
print(db.execute("SELECT user_id, policy_tag, hex(substr(content_encrypted, 1, 16)) FROM memories LIMIT 3").fetchall())
EOF
```

You should see `0002` as the version, password hashes starting with `$2b$`
(bcrypt), and memory content that is unreadable bytes. Now run the migrations by
hand:

```bash
alembic current    # which revision the database is on
alembic history    # the chain: 0001 -> 0002
```

The migrations import the app's models, so `alembic.ini` sets `prepend_sys_path`
to put the repository on Python's import path; see "What went wrong" below.

## What went wrong, and the fix

1. **There were no migrations.** Tables were made with `create_all()`, so the new
   audit-log index would never have reached an existing database. Fix: Alembic,
   with a baseline that adopts old databases in place, migrations run at
   startup, and the drift test above. Three tests in `tests/test_migrations.py`
   cover a new database, an old database with data in it, and drift.
2. **A migration could have destroyed evidence.** Adding a unique index to a
   table that already breaks the rule fails halfway through. Migration 0002
   checks first and tells the operator to export the audit log before doing
   anything. Lesson: a migration that touches security data must never guess.
3. **The `alembic` command could not import the app.** A command installed by
   pip does not put the current directory on Python's import path (`python -m`
   does), so `env.py` stopped at `from backend.models import Base` with
   `No module named 'backend'`. Fix: `prepend_sys_path = %(here)s` in
   `alembic.ini`, with `path_separator = os` so a folder name with a space is not
   split in two. A test in `tests/test_migrations.py` runs the real command from
   another directory, on a copy of the code in a folder with a space in its name.

## Build it yourself

Give your notes API from chapter 3 a database. Turn `notes.py` into a function
`create_app(database_url)` so each test can use its own file.

Write the tests first:

```python
from fastapi.testclient import TestClient
from notes import create_app

def test_note_survives_a_restart(tmp_path):
    url = f"sqlite:///{tmp_path / 'notes.db'}"
    first = TestClient(create_app(url))
    note_id = first.post("/notes", json={"owner": "ana", "text": "hello"}).json()["id"]
    second = TestClient(create_app(url))          # a new app on the same file
    assert second.get(f"/notes/{note_id}").json()["text"] == "hello"

def test_search_cannot_be_injected(tmp_path):
    client = TestClient(create_app(f"sqlite:///{tmp_path / 'notes.db'}"))
    client.post("/notes", json={"owner": "ana", "text": "secret"})
    r = client.get("/notes/search", params={"owner": "x' OR '1'='1"})
    assert r.json() == []
```

Then:

1. Make both pass with SQLAlchemy models and a `get_db` dependency.
2. Write the search first with an f-string, watch the injection test fail, then
   fix it with a bound parameter. Seeing the attack work once is the lesson.
3. Run `alembic init migrations`, generate the first revision with
   `alembic revision --autogenerate -m "notes"`, read the file it wrote, and
   add a drift test like the one above.
4. Add a `created_at` column with a new migration, and check an old database
   file upgrades without losing notes.

## Check yourself

1. Why does `create_all()` not replace migrations?
2. What does `alembic_version` store, and what does "upgrade to head" do?
3. Which column in `memories` would an attacker with a copy of the database
   most want, and why is it of little use to them?
4. Why does migration 0002 check for forks before creating the index, rather than
   letting the database fail?
5. Rewrite `SELECT * FROM users WHERE user_id = '` + `name` + `'` safely.

## Go deeper

- [SQLAlchemy 2.0 unified tutorial](https://docs.sqlalchemy.org/en/20/tutorial/)
- [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html) and
  [autogenerate](https://alembic.sqlalchemy.org/en/latest/autogenerate.html)
- [Alembic batch mode for SQLite](https://alembic.sqlalchemy.org/en/latest/batch.html)
- [OWASP SQL Injection Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html)

Next: [5. Authentication and access control](05-authentication-and-access.md)
