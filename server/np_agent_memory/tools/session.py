"""Session-start tool: register and orient in a single call.

Every agent session used to open with the same four or five calls
(``agent_register``, ``agent_describe``, ``memory_query``, ``inbox_check`` and
often ``handover_latest``). ``session_start`` composes those existing core
functions — so validation, identity and transaction semantics are unchanged —
and returns a compact orientation payload with short text previews. The
individual tools remain the way to page further or read full text. See ADR 0009.
"""

from __future__ import annotations

import sqlite3
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from np_agent_memory.db import open_connection
from np_agent_memory.tools._common import clamp_limit, truncate
from np_agent_memory.tools.agents import describe_agent, register_agent
from np_agent_memory.tools.handovers import latest_handover
from np_agent_memory.tools.inbox import inbox_check
from np_agent_memory.tools.memory import query_memory
from np_agent_memory.tools.todos import open_todo_preview

# Text previews are deliberately much shorter than the per-domain tools'
# defaults: this payload lands in every session's context window.
_PREVIEW_LEN = 280


def _preview(item: dict[str, Any], field: str) -> None:
    """Clip ``item[field]`` to the preview length, flagging truncation in place."""
    value = item.get(field)
    if value is None:
        return
    clipped, truncated = truncate(value, _PREVIEW_LEN)
    item[field] = clipped
    if truncated:
        item[f"{field}_truncated"] = True


def start_session(
    conn: sqlite3.Connection,
    *,
    agent_cwd: str,
    limit: int,
    name: str | None = None,
    workstream: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Register the calling agent and return a compact orientation snapshot."""
    # Validate before the registration write so a bad limit has no side effect.
    limit = clamp_limit(limit)
    registered = register_agent(
        conn,
        agent_cwd=agent_cwd,
        name=name,
        workstream=workstream,
        description=description,
    )
    described = describe_agent(conn, agent_cwd=agent_cwd)
    notes = query_memory(conn, agent_cwd=agent_cwd, limit=limit, full=True)
    inbox = inbox_check(conn, agent_cwd=agent_cwd, limit=limit, full=True)
    todos = open_todo_preview(conn, agent_cwd=agent_cwd, limit=limit)
    handover = latest_handover(conn, agent_cwd=agent_cwd)["handover"]

    agent = {
        "registered": registered["registered"],
        "name": registered["name"],
        "workstream": registered["workstream"],
        "description": registered["description"],
        "canonical_path": registered["canonical_path"],
    }
    _preview(agent, "description")

    recent_notes = []
    for note in notes["notes"]:
        item = {
            key: note[key]
            for key in ("id", "timestamp", "category", "topic", "content")
        }
        _preview(item, "content")
        recent_notes.append(item)

    unread = []
    for message in inbox["messages"]:
        item = {
            key: message[key]
            for key in ("id", "from_label", "subject", "body", "priority", "sent_at")
        }
        _preview(item, "body")
        unread.append(item)

    latest = None
    if handover is not None:
        latest = {key: handover[key] for key in ("id", "saved_at", "summary")}
        _preview(latest, "summary")

    return {
        "agent": agent,
        "counts": {
            "open_todos": described["open_todos"],
            "active_blockers": described["active_blockers"],
            "unread_messages": described["unread_messages"],
        },
        "recent_notes": recent_notes,
        "more_notes": notes["next_cursor"] is not None,
        "open_todos": todos["todos"],
        "more_todos": todos["more"],
        "unread_inbox": unread,
        "more_inbox": inbox["next_cursor"] is not None,
        "latest_handover": latest,
    }


def register_session_tools(mcp: FastMCP) -> None:
    """Register the session-start tool on the FastMCP instance."""

    @mcp.tool()
    def session_start(
        agent_cwd: Annotated[
            str,
            Field(description="Your absolute repository root (git rev-parse)."),
        ],
        limit: Annotated[
            int,
            Field(
                description=(
                    "Max recent notes, open todos, AND unread messages to return "
                    "(each server-capped at 200); 10 is a good default."
                )
            ),
        ],
        name: Annotated[
            str | None,
            Field(description="Optional name; only set on first registration."),
        ] = None,
        workstream: Annotated[
            str | None,
            Field(description="Optional workstream/grouping label."),
        ] = None,
        description: Annotated[
            str | None,
            Field(description="Optional short description of this agent's role."),
        ] = None,
    ) -> dict[str, Any]:
        """Start a session: register yourself and get your orientation in one call.

        Call this once on your first turn instead of agent_register +
        agent_describe + memory_query + inbox_check + handover_latest.
        Registration follows agent_register's rules (idempotent, sticky name,
        never revives a soft-deleted agent). Returns your identity, open-work
        counts, recent notes, open todo previews, unread messages and the latest
        handover's summary. Text is clipped to short previews
        (``*_truncated`` flags it);
        use memory_query / inbox_check / handover_latest with full=true for
        complete text or more pages. Call todo_list for more open todos. Reading
        here does not mark messages read.
        """
        with open_connection() as conn:
            return start_session(
                conn,
                agent_cwd=agent_cwd,
                limit=limit,
                name=name,
                workstream=workstream,
                description=description,
            )
