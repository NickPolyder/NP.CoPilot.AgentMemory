# ADR 0011 — Close quarantined handovers after a processed replacement

- **Status:** Accepted
- **Date:** 2026-12-17
- **Decider:** Nick Polyderopoulos
- **Related:** [ADR 0007](0007-handover-dead-letter.md),
  [`server/np_agent_memory/tools/handovers.py`](../../server/np_agent_memory/tools/handovers.py),
  [`server/np_agent_memory/migrations/0005_add_handovers_close.sql`](../../server/np_agent_memory/migrations/0005_add_handovers_close.sql)

## Context

ADR 0007 made quarantine terminal: a handover that exhausts its claim attempts
stays in `handover_quarantined` for triage. In practice, a producer saves a
corrected handover, and the consumer then ingests and acks it. The original
quarantined record still appears in the triage list, with no safe way to mark
it as resolved.

Consumers on other machines asked for an explicit, auditable way to close
those records without deleting them or editing report content.

## Decision Drivers

- Keep the original body, metadata, retry count and error history.
- Require proof that a replacement was actually processed.
- Make the operation explicit, idempotent and auditable.
- Keep claim, ack, release and pagination behavior unchanged.
- Don't infer authorization or close records automatically.

## Options Considered

### Option 1: Delete the quarantined row

**Pros:**
- Simple; the triage list is clean.

**Cons:**
- Loses the original report and its error history. Not auditable.

### Option 2: Close automatically when any later handover is acked

**Pros:**
- No extra tool call.

**Cons:**
- Infers that a later handover replaces the failed one, which may be wrong.

### Option 3: Explicit close tool with archive columns

Add `handover_close_quarantined(consumer_id, handover_id,
replacement_handover_id, reason)`. It records `closed_at`, `closed_by`,
`close_reason` and `replacement_handover_id` on the original row.

**Pros:**
- Explicit, auditable and reversible by inspection; nothing is deleted.
- Validates the replacement before closing.

**Cons:**
- Adds one tool and one migration.

## Decision

**Option 3.** The close succeeds only when all of these hold:

- The original is quarantined, not yet closed, and was quarantined by
  `consumer_id`.
- The replacement exists, is a different handover (from any agent), isn't
  quarantined, and was acked (`consumed_at` set) by `consumer_id`.
- `reason` is non-blank and at most 4096 characters.

Repeating the same close (same consumer and replacement) returns
`already_closed` and keeps the original reason. A close with a different
consumer or replacement on an already-closed record is rejected.

`handover_quarantined` hides closed records by default. `include_closed=true`
shows them with their close fields.

A table CHECK requires the four close columns to be all null or all set, and
allows closing only quarantined rows. There is no foreign key on
`replacement_handover_id`: it is an audit reference only. The replacement may
come from any agent, because the corrected report isn't always saved by the
original producer.

## Consequences

### Positive

- Triage lists show only unresolved dead letters by default.
- The full history of the failed handover remains available.

### Negative

- One more tool in the advertised schema.
- If the replacement's agent is later hard-purged, the closed record keeps a
  `replacement_handover_id` that points to a deleted handover.

## Follow-Up Actions

- [ ] Update the Connects `ingest-handovers` skill to use the close tool after
  a corrected replacement is acked.
