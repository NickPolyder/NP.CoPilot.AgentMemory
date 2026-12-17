# ADR 0010 — Include open todo previews in `session_start`

- **Status:** Accepted
- **Date:** 2026-12-17
- **Decider:** Nick Polyderopoulos
- **Related:** [ADR 0009](0009-session-start-tool.md),
  [`server/np_agent_memory/tools/session.py`](../../server/np_agent_memory/tools/session.py),
  [`server/np_agent_memory/tools/todos.py`](../../server/np_agent_memory/tools/todos.py)

## Context

ADR 0009 added `session_start` to replace repeated startup calls with one
compact orientation result. A follow-up test session still needed `todo_list`
to learn which tasks were open: `session_start` returned only the open-todo
count.

Usage statistics from another machine, captured on 2026-12-17, show
`todo_list` was the most-used tool in the measured period: 809 calls across
164 sessions. This makes a small todo preview a high-value addition to the
session-start path.

## Decision Drivers

- Avoid a follow-up `todo_list` call just to identify current work.
- Keep startup results bounded and concise.
- Keep `todo_list` as the source for full descriptions and pagination.
- Return only open todos, consistent with the `open_todos` count.

## Options Considered

### Option 1: Keep only the open-todo count

**Pros:**
- Smallest possible startup result.
- No extra query or response fields.

**Cons:**
- Agents often need a separate `todo_list` call to know what work is open.

### Option 2: Include a compact preview of open todos

Return up to the required `limit` of open todos with `id`, `title`, `status`
and `priority`, plus a `more_todos` flag.

**Pros:**
- Avoids the common follow-up call to identify open tasks.
- Keeps each preview small and bounded.
- Leaves detailed descriptions and paging to `todo_list`.

**Cons:**
- Adds one short list to every startup response.

## Decision Matrix

| Criterion | Weight | Count only | Compact preview |
|---|---|---|---|
| Startup follow-up calls | High | ❌ Often needed | ✅ Usually avoided |
| Result size | Medium | ✅ Smallest | ⚠️ Bounded extra |
| Full detail and pagination | Medium | ✅ `todo_list` | ✅ `todo_list` |

## Decision

**Option 2.** `session_start` returns the most recently created open todos,
limited by the same required `limit` as notes and inbox messages. Each preview
contains only `id`, `title`, `status` and `priority`. `more_todos` is true when
additional open todos exist. Completed and cancelled todos are excluded.
Agents call `todo_list` when they need descriptions, filtering, priority
ordering or more pages.

## Consequences

### Positive

- The frequent session-start follow-up can be avoided while preserving a small
  response.
- The preview uses the same open statuses represented by the existing summary
  count: `pending`, `in_progress` and `blocked`.

### Negative

- Startup performs one additional bounded read and returns more data.
- The preview is recent-first and doesn't support cursors; `todo_list` remains
  necessary for complete results.

## Follow-Up Actions

- [ ] Check other machines' usage counts after the updated plugin is deployed.
