# Learn SentinelCore

A guide for someone who has never seen this project and wants to understand it,
and then build their own version. It covers every idea the code uses: web APIs,
databases, passwords and tokens, encryption, policies, audit logs, large language
models, AI agents, how agents get attacked, and how this project defends them.

Nothing here assumes you already know security or AI. Each idea is explained
first, then shown in the real code, then turned into something you build.

## Who this is for

You need:

- **Basic Python:** functions, classes, dictionaries, `pip install`, virtual environments.
- **A terminal:** running commands, `cd`, environment variables.
- **Git basics:** clone, branch, commit.

You do not need to know FastAPI, SQL, cryptography, JWT, LLMs or AI security. If
basic Python is new to you, work through the official
[Python tutorial](https://docs.python.org/3/tutorial/) first (chapters 1 to 9).

## Two ways to use it

| Track | You want to | Do this |
|---|---|---|
| **Understand** | Know what the project does and why | Read chapters 1 to 14 in order. Run every "Try it" block. |
| **Build** | Write your own version from an empty folder | Read a chapter, then do its "Build it yourself" step. [build-your-own.md](build-your-own.md) puts all the steps in order as one project. |

Every chapter has the same parts:

- **Why it matters here:** the problem in this project that the idea solves.
- **The idea:** the concept in plain words.
- **In the code:** where it lives, with short excerpts.
- **Try it:** commands you can run.
- **What went wrong, and the fix:** a real bug found in this code, and how it was fixed.
  Mistakes teach more than finished code.
- **Build it yourself:** an exercise, with tests that tell you when you are done.
- **Check yourself:** questions. If you can answer them without looking, move on.
- **Go deeper:** a few trusted sources.

## Chapters

| # | Chapter | You will learn |
|---|---|---|
| 1 | [What SentinelCore is and why it exists](01-what-and-why.md) | The problem, the idea of a data-flow firewall, the architecture, a tour of the code |
| 2 | [Set up and run it](02-setup-and-first-run.md) | Install, create keys, run the server, the demo and the tests |
| 3 | [Web APIs with FastAPI](03-web-apis.md) | HTTP, routes, request validation, dependency injection, app startup |
| 4 | [Databases and migrations](04-databases-and-migrations.md) | Tables, the SQLAlchemy ORM, sessions and transactions, Alembic |
| 5 | [Authentication and access control](05-authentication-and-access.md) | Password hashing, JWT, roles, rate limits, lockout |
| 6 | [Encryption and keys](06-encryption-and-keys.md) | AES-256-GCM, nonces, key checks, key rotation |
| 7 | [Policies and PII](07-policies-and-pii.md) | Policy as data, validation, retention, PII detection and redaction |
| 8 | [Audit logs](08-audit-logs.md) | Hash chains, race conditions, what a log can and cannot prove |
| 9 | [LLMs and agents](09-llms-and-agents.md) | Tokens, chat APIs, tool calling, agent loops, MCP, memory and RAG |
| 10 | [Attacking AI agents](10-attacking-ai-agents.md) | Prompt injection, tool poisoning, data exfiltration, threat modelling |
| 11 | [The data-flow firewall](11-the-data-flow-firewall.md) | Labels, taint tracking, sources and sinks, egress policy, CaMeL and FIDES |
| 12 | [Testing and engineering practice](12-testing-and-engineering.md) | Test-first development, testing at the API, CI, dependency locks, linting |
| 13 | [Cloud and detection](13-cloud-and-detection.md) | AWS, Terraform, KMS, SIEM, Sigma rules (Phases 3 and 4, preview) |
| 14 | [Measuring security](14-measuring-security.md) | AgentDojo, MCPTox, attack success rate against task completion |
| — | [Build your own: the project path](build-your-own.md) | Ten milestones from an empty folder to a working mini SentinelCore |
| — | [Glossary](glossary.md) | Every term in one place |

## Where this guide stands

The project is built in phases (see [ROADMAP.md](../ROADMAP.md)). Chapters 1 to 10
and 12 describe code that exists today. Chapters 11, 13 and 14 describe what is
being built next; they say so at the top, and each will be expanded as its phase
lands. When the code and this guide disagree, the code is right: please open an
issue.

Related documents: [ARCHITECTURE.md](../ARCHITECTURE.md) (how the code fits
together), [THREAT_MODEL.md](../THREAT_MODEL.md) (what it defends against).
