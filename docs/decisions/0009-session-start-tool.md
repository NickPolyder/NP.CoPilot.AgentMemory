# ADR 0009 — Collapse session-start orientation into `session_start`

- **Status:** Accepted
- **Date:** 2026-12-17
- **Decider:** Nick Polyderopoulos
- **Related:** [`server/np_agent_memory/tools/session.py`](../../server/np_agent_memory/tools/session.py),
  [`server/np_agent_memory/tools/_schema.py`](../../server/np_agent_memory/tools/_schema.py),
  [`skills/agent-memory/SKILL.md`](../../skills/agent-memory/SKILL.md),
  [`templates/agent-memory-usage.instructions.md`](../../templates/agent-memory-usage.instructions.md)

## Context

The goal is to reduce the context-window footprint of the plugin.
Tool-call telemetry from local Copilot CLI session logs (`events.jsonl`, last
90 days, one machine) shows usage is dominated by the session-start ritual:

| Tool | Calls | Sessions |
|---|---|---|
| `handover_save` | 40 | 17 |
| `agent_register` | 18 | 18 |
| `agent_describe` | 18 | 18 |
| `memory_query` | 18 | 18 |
| `inbox_check` | 18 | 18 |
| `handover_latest` | 11 | 11 |
| everything else | ≤ 2 each | — |

Every session therefore pays four to five round trips, four to five tool
schemas, and four to five full-size result payloads (2,000-char previews for
notes, messages and handover bodies) just to orient itself.

Advertised tool schemas were separately compacted (docstring `Args:`/`Returns:`
sections, Pydantic titles and nullable `anyOf`s stripped), cutting the advertised
surface from ~12.2k to ~7.6k tokens.

## Decision Drivers

- Reduce per-session context consumption on the hot path.
- Keep identity, validation and multi-process semantics unchanged.
- Don't break existing callers, workflows or older instructions.
- Keep the required-`limit` rule for every list/query tool.

## Options Considered

### Option 1: Keep the multi-call ritual

**Pros:** no change. **Cons:** pays the full cost every session.

### Option 2: Generic `ops_search` + `ops_call` (or code-execution) facade

Replace the tool surface with a search tool and a dispatcher.
**Pros:** small fixed schema cost for clients that load all tools eagerly.
**Cons:** Copilot CLI already defers MCP tool schemas, so the unused long tail
is cheap there. It doesn't reduce round trips or result size on the hot path.
It weakens per-tool permission prompts, and code execution adds sandboxing and
identity-spoofing risk.

### Option 3: A composite `session_start` tool alongside the existing tools

**Pros:** one round trip and one schema. Compact previews shrink the result
payload. It reuses the existing core functions. It's additive.
**Cons:** one more tool. Orientation content is fixed, not configurable.

## Decision Matrix

| Criterion | Weight | Option 1 | Option 2 | Option 3 |
|---|---|---|---|---|
| Hot-path context saved | High | ❌ None | ⚠️ Schemas only | ✅ Schemas + results |
| Round trips at start | Medium | ❌ 4–5 | ❌ ≥ 4–5 | ✅ 1 |
| Safety / identity model | High | ✅ | ⚠️ Weaker | ✅ Unchanged |
| Backward compatibility | High | ✅ | ❌ Breaking | ✅ Additive |

## Decision

**Option 3.** Add `session_start(agent_cwd, limit, name?, workstream?,
description?)`. It composes `register_agent`, `describe_agent`, `query_memory`,
`inbox_check` and `latest_handover`. It returns:

- `agent` — registration outcome, name, workstream, description, canonical path;
- `counts` — `open_todos`, `active_blockers`, `unread_messages`;
- `recent_notes` — the newest `limit` notes (`id`, `timestamp`, `category`,
  `topic`, `content`), plus `more_notes`;
- `unread_inbox` — the newest `limit` unread messages (`id`, `from_label`,
  `subject`, `body`, `priority`, `sent_at`), plus `more_inbox`;
- `latest_handover` — `id`, `saved_at`, `summary` only (no body), or null.

Free text (note content, message body, handover summary, agent description) is
clipped to 280 characters. A `*_truncated` flag marks clipped fields. Callers use
the existing tools with `full=true` for complete text or further pages.

Rules:

- `limit` is required, validated **before** the registration write, and
  server-capped. It applies to notes and inbox independently.
- Registration keeps `agent_register` semantics: idempotent, sticky name,
  never revives a soft-deleted agent.
- Reading the inbox preview does not mark messages read.
- The existing tools are unchanged. Only the documented session-start steps move
  to `session_start`.

## Consequences

### Positive

- One call instead of four to five. On a fixture with 10 notes and a handover,
  the result payload dropped from ~19.9k to ~5.1k characters (−74%).
- No schema, migration or identity changes. The individual tools remain for detail.

### Negative

- One more tool in the surface (32).
- Previews are fixed at 280 characters. Agents needing more must call the
  detailed tools.

### Risks

- Composition spans several short transactions, so the snapshot isn't atomic.
  Mitigation: acceptable for orientation. Each read is internally consistent.
- Agents on old instructions keep the multi-call ritual. Mitigation: update the
  bundled skill and the usage-instructions template.

## Follow-Up Actions

- [ ] Revisit an `ops_search`/`ops_call` facade for the cold long tail only if
  a non-deferring client becomes a target.
- [ ] Re-run the usage telemetry on other machines to confirm the pattern.
