-- 0005_add_handovers_close.sql: archive-close support for quarantined handovers.
-- A quarantined (dead-lettered) handover can be closed once a corrected
-- replacement handover was successfully processed by the same consumer.
-- Closing only records who/when/why/replacement; the original row, body,
-- metadata, retry and error history are kept. Closed rows are hidden from the
-- default handover_quarantined listing. See ADR 0011.
--
-- replacement_handover_id deliberately has no foreign key: it is an audit
-- reference only. The replacement may belong to another agent, and a later
-- hard purge of that agent may leave the reference pointing to a deleted row.

alter table handovers add column closed_at text;
alter table handovers add column closed_by text;
alter table handovers add column close_reason text;
alter table handovers add column replacement_handover_id text
  check (
    (closed_at is null and closed_by is null
      and close_reason is null and replacement_handover_id is null)
    or (closed_at is not null and closed_by is not null
      and close_reason is not null and replacement_handover_id is not null
      and quarantined_at is not null
      and replacement_handover_id <> id)
  );
