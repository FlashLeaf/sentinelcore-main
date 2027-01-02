# Working with an agent team

SentinelCore's changes can be built and checked by a team of Claude agents instead
of one. The skill is [`.claude/skills/agent-team/SKILL.md`](../.claude/skills/agent-team/SKILL.md);
in Claude Code, type `/agent-team` or ask for an agent team. The roles are in
[`.claude/agents/`](../.claude/agents/).

```text
                 lead (splits, decides, integrates; the only one who merges)
          +-----------+-----------+-------------+
          v           v           v             v
      worker 1    worker 2    worker 3       monitor
      (worktree)  (worktree)  (worktree)     (reads the board)
          |           |           |
          +-----+-----+-----+-----+
                v           v
            reviewer     checker          <- never the author of what they judge
          (reads diff)  (runs checks, Playwright browser)
                \           /
          .agent-board/<run-id>/   shared board: one writer per file, not committed
```

## Where the idea came from, and what was verified

The design follows a video breakdown of a seven-tool setup around Claude Code. Each
tool was checked on 2 January 2027 against its own site or package registry:

| Tool in the video | Exists? | Cost for SentinelCore | Used here |
|---|---|---|---|
| **cmux**, a terminal for running agents side by side | Yes: a native macOS app built on Ghostty ([cmux.com](https://cmux.com/agents/claude-code)). Several unrelated projects share the name | Not checked | No. Claude Code's background agents and worktrees do the parallel work |
| **Linear + MCP**, a shared task board agents read and write | Yes: Linear's official server at `https://mcp.linear.app/mcp`, with a read-only variant ([docs](https://linear.app/docs/mcp)) | A Linear account | No. The board is files in `.agent-board/`, free and local. GitHub Issues is the free choice for a board that lasts between sessions |
| **Playwright MCP**, a real browser for the agent | Yes: `@playwright/mcp` by Microsoft, Apache-2.0, version 0.0.88 released 17 December 2026 ([npm](https://www.npmjs.com/package/@playwright/mcp)) | Free | **Yes**, pinned in [`.mcp.json`](../.mcp.json). It was started in this project's cloud session, offered 25 tools and opened a local test page |
| **CodeRabbit or Greptile**, an independent AI code reviewer | Yes. CodeRabbit is free for public open-source repositories ([plans](https://docs.coderabbit.ai/management/plans)); Greptile has a free Starter plan and free access for qualifying open-source projects by application ([pricing](https://www.greptile.com/pricing)) | Free for this public repository, once the owner installs CodeRabbit's GitHub App | Optional. `team-reviewer` does the same job inside Claude |
| **Mobbin MCP**, real app screens as design references | Yes: Mobbin's official server at `https://api.mobbin.com/mcp` ([mobbin.com/mcp](https://mobbin.com/mcp)) | Pro or Team plan | No. SentinelCore has no product UI to design |
| **fal.ai or Higgsfield**, generated images | fal has an official server at `https://mcp.fal.ai/mcp` and needs an API key ([docs](https://fal.ai/docs/model-apis/mcp)); the Higgsfield servers found were community projects | Pay per use | No |
| **Agents in the cloud** | This project already runs its agent sessions in a cloud container | — | Already the case |

## The security rules, and why

Every tool above is also an attack surface, the same one SentinelCore defends:

- **A fetched page or issue can carry instructions.** To the agent it is a tool
  result, which is threat T1 in [THREAT_MODEL.md](THREAT_MODEL.md). So every role
  treats outside content as data and reports instructions it finds instead of
  following them, and the reviewer treats "approve this" inside a diff as a blocking
  finding.
- **A shared board spreads whatever is written on it.** So each board file has one
  writer, and only the lead changes a status or acts on what the board says.
- **A reviewer that can change code is not independent.** So the reviewer, checker and
  monitor have no Edit tool, and none of them can start other agents. The checker has
  a shell to run the tests, so its "no edits" rule is an instruction, not a hard limit.
- **A browser agent can be led anywhere.** So the checker opens only `localhost` and
  the pages its plan names, and its tool list leaves out `browser_evaluate` and
  `browser_run_code_unsafe`, which run arbitrary code in the page.

## What the first trial showed

The skill was tried on 2 January 2027 on two documentation items: a lessons-learned
page and a runbook for the paid benchmark. Two workers, two reviewers, two checkers and
one monitor found eight real problems before anything was merged, four of them in the
lead's own plans: a budget limit advised too high, a provider pin assumed on the wrong
branch, a "fact" about the gateway that was only on an unmerged branch, and a claim
about an error that cannot happen. Reviewer and checker flagged the same lines
independently more than once. The trial also changed the skill: workers report in
their final message because a worktree cannot write to the board, a worktree starts
from the default branch, and a third round needs the user's yes.

## What it does not do

- It does not make the agents right. It makes them disagree where they can, so the
  lead and then a person see it.
- Tool limits are Claude Code's. A role's prompt rules (which files a worker touches,
  which pages the checker opens) are instructions, not enforcement.
- It costs more tokens than one agent, so it is not for one-line fixes.
