# The daily cycle

SentinelCore moves one small step at a time, with three skills that each do one job:

```text
  1. debate       decide the next small step       researcher, advocate, critic,
     /debate      against docs/GOAL.md             moderator, judge
        |
        |  a decision record in docs/decisions/  ->  the owner approves it (or not)
        v
  2. agent-team   build it, test-first             lead, workers, reviewer,
     /agent-team                                   checker, monitor
        |
        |  a pull request  ->  reviewed, CI green  ->  the owner merges it
        v
  3. explain      write it up for an interview     explainer, checker
     /explain     in docs/explained/
```

| Skill | Decides | Builds | Writes to the repository |
|---|---|---|---|
| [`debate`](../.claude/skills/debate/SKILL.md) | the next step, or no change today | nothing | a decision record, by pull request |
| [`agent-team`](../.claude/skills/agent-team/SKILL.md) | nothing new: it follows the approved plan | the code and tests | a pull request |
| [`explain`](../.claude/skills/explain/SKILL.md) | nothing | nothing | an explanation, by pull request |

## The pace

- **One small step a day** is the default, and a day with no change is fine.
- Each step is built, tested and merged before the next is debated.
- Each merged step is explained before it is forgotten.
- The owner approves at two points: the decision, and the merge. No skill skips them.

## What the owner does

1. Read the day's decision record and approve it, change it or say no.
2. Ask for the build: "build today's decision".
3. Review the pull request and merge it.
4. Ask for the explanation, and read it until you could give the 2-minute version.

## Running the debate every day

A scheduled task can start `/debate` once a day. It stops at the decision record's pull
request; it never builds or merges anything on its own. Each run costs tokens, so a
quick debate (researcher and judge only) suits a quiet day.

## What the web can and cannot reach

Only the debate's researcher reads the web: WebSearch and WebFetch, and Playwright MCP
for pages that need a real browser. In a cloud session whose network allows only some
hosts, Playwright reaches only those hosts, so the researcher works mainly through
WebSearch there.
