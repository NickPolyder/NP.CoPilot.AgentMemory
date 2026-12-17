---
applyTo: '**'
---

# Use agent-memory (np-agent-memory plugin)

On your **first turn** each session, register and orient yourself:

1. Resolve your canonical root: `git rev-parse --show-toplevel`.
2. `np-agent-memory-session_start(agent_cwd=<root>, limit=10,
   name="<this-agent>", workstream="<workstream>")` — idempotent; safe every
   session. One call registers you and returns open-work counts, your recent
   notes, open todos, unread messages and your latest handover summary as short
   previews. Use `todo_list` for more todos, and `memory_query` / `inbox_check` /
   `handover_latest` with `full=true` only when you need complete text or pages.

During the session:

- **Log decisions and non-obvious progress** with
  `np-agent-memory-memory_log` (`category` ∈ `progress`/`decision`/`note`).
  Skip routine/obvious chatter.
- **Track work that outlives the session** with `np-agent-memory-todo_*`.
- **Record real impediments** with `np-agent-memory-blocker_*`.
- **Coordinate** by sending `np-agent-memory-inbox_send` to another agent (by
  name or canonical path); ack what you receive. Use
  `np-agent-memory-agent_list` to discover which peers are registered.

At session end, save a handover with `np-agent-memory-handover_save` (or run the
`handover-report` skill). Do not create unsolicited or duplicate per-session
handover Markdown exports. This does not prohibit truthful updates to existing
project-required or cross-agent records (including Markdown handovers), or a
new artifact explicitly required by the user, project policy, or active workflow.
Keep session persistence in the plugin; prefer references over duplicate timelines.

See the bundled **agent-memory** skill for the full tool reference and the
`agent_cwd` contract.
