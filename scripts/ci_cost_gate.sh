#!/usr/bin/env bash
# The cost gate as CI runs it. On a pull request it also reads the base branch's
# docs/cost/budget.json, so a finished phase cannot be edited, the current phase
# cannot move backwards, and every raised figure is printed for the reviewer.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
gate=(python -I "$here/cost_check.py" --root .)
if [ "${GITHUB_EVENT_NAME:-}" = pull_request ]; then
  base="${GITHUB_BASE_REF:?pull_request without GITHUB_BASE_REF}"
  git fetch --no-tags --depth=1 origin "refs/heads/$base"
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  if git show "FETCH_HEAD:docs/cost/budget.json" > "$tmp/budget.json" 2>/dev/null; then
    echo "cost gate: comparing the budget with $base ($(git rev-parse --short FETCH_HEAD))"
    exec "${gate[@]}" --base-budget "$tmp/budget.json"
  fi
  echo "cost gate: $base has no docs/cost/budget.json yet (this change adds it); base comparison skipped"
fi
exec "${gate[@]}"
