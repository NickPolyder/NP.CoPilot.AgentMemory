"""Tests for the session_start tool (tools/session)."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from pathlib import Path

import pytest
from np_agent_memory.db import open_connection
from np_agent_memory.startup import init_db
from np_agent_memory.tools.agents import purge_agent, register_agent
from np_agent_memory.tools.handovers import save_handover
from np_agent_memory.tools.inbox import inbox_check, inbox_send
from np_agent_memory.tools.memory import log_memory
from np_agent_memory.tools.session import start_session
from np_agent_memory.tools.todos import add_todo, update_todo


@pytest.fixture
def db_conn(tmp_path: Path) -> Generator[sqlite3.Connection, None, None]:
    db_path = init_db(tmp_path / "data")
    with open_connection(db_path) as conn:
        yield conn


def _dir(tmp_path: Path, name: str) -> str:
    path = tmp_path / name
    path.mkdir()
    return str(path)


def test_first_call_registers_and_returns_empty_orientation(
    db_conn: sqlite3.Connection, tmp_path: Path
) -> None:
    cwd = _dir(tmp_path, "repo")

    out = start_session(db_conn, agent_cwd=cwd, limit=10, workstream="ws")

    assert out["agent"]["registered"] == "new"
    assert out["agent"]["name"] == "repo"
    assert out["agent"]["workstream"] == "ws"
    assert out["counts"] == {
        "open_todos": 0,
        "active_blockers": 0,
        "unread_messages": 0,
    }
    assert out["recent_notes"] == []
    assert out["open_todos"] == []
    assert out["more_todos"] is False
    assert out["unread_inbox"] == []
    assert out["latest_handover"] is None
    assert out["more_notes"] is False and out["more_inbox"] is False


def test_returns_compact_snapshot_of_existing_state(
    db_conn: sqlite3.Connection, tmp_path: Path
) -> None:
    cwd = _dir(tmp_path, "repo")
    peer = _dir(tmp_path, "peer")
    register_agent(db_conn, agent_cwd=cwd, name="me")
    register_agent(db_conn, agent_cwd=peer, name="peer")
    for i in range(3):
        log_memory(db_conn, agent_cwd=cwd, category="note", content=f"n{i}")
    log_memory(db_conn, agent_cwd=cwd, category="decision", content="x" * 1_000)
    inbox_send(db_conn, agent_cwd=peer, to="me", subject="hi", body="y" * 1_000)
    add_todo(db_conn, agent_cwd=cwd, title="t", priority="urgent")
    save_handover(db_conn, agent_cwd=cwd, summary="did things", body_md="z" * 5_000)

    out = start_session(db_conn, agent_cwd=cwd, limit=2, name="ignored")

    assert out["agent"]["registered"] == "existing"
    assert out["agent"]["name"] == "me"  # sticky name
    assert out["counts"] == {
        "open_todos": 1,
        "active_blockers": 0,
        "unread_messages": 1,
    }
    assert out["open_todos"] == [
        {
            "id": out["open_todos"][0]["id"],
            "title": "t",
            "status": "pending",
            "priority": "urgent",
        }
    ]
    assert out["more_todos"] is False

    assert len(out["recent_notes"]) == 2 and out["more_notes"] is True
    newest = out["recent_notes"][0]
    assert newest["category"] == "decision"
    assert len(newest["content"]) == 280 and newest["content_truncated"] is True
    assert set(newest) == {
        "id",
        "timestamp",
        "category",
        "topic",
        "content",
        "content_truncated",
    }
    assert "content_truncated" not in out["recent_notes"][1]

    (message,) = out["unread_inbox"]
    assert message["from_label"] and message["subject"] == "hi"
    assert len(message["body"]) == 280 and message["body_truncated"] is True

    handover = out["latest_handover"]
    assert set(handover) == {"id", "saved_at", "summary"}
    assert handover["summary"] == "did things"

    # Previewing must not mark messages read.
    assert inbox_check(db_conn, agent_cwd=cwd, limit=10)["count"] == 1


def test_todo_preview_is_bounded_and_contains_open_items_only(
    db_conn: sqlite3.Connection, tmp_path: Path
) -> None:
    cwd = _dir(tmp_path, "repo")
    register_agent(db_conn, agent_cwd=cwd)
    for title in ("older", "newer", "newest"):
        add_todo(db_conn, agent_cwd=cwd, title=title)
    # Completed work should not appear in the startup preview.
    completed = add_todo(db_conn, agent_cwd=cwd, title="done")
    update_todo(
        db_conn,
        agent_cwd=cwd,
        todo_id=completed["id"],
        status="done",
    )

    out = start_session(db_conn, agent_cwd=cwd, limit=2)

    assert [todo["title"] for todo in out["open_todos"]] == ["newest", "newer"]
    assert all(
        set(todo) == {"id", "title", "status", "priority"} for todo in out["open_todos"]
    )
    assert all(
        todo["status"] in {"pending", "in_progress", "blocked"}
        for todo in out["open_todos"]
    )
    assert out["more_todos"] is True


def test_invalid_limit_rejected_before_registration(
    db_conn: sqlite3.Connection, tmp_path: Path
) -> None:
    cwd = _dir(tmp_path, "repo")

    with pytest.raises(ValueError, match="limit must be >= 1"):
        start_session(db_conn, agent_cwd=cwd, limit=0)

    assert db_conn.execute("select count(*) from agents").fetchone()[0] == 0


def test_soft_deleted_agent_is_not_revived(
    db_conn: sqlite3.Connection, tmp_path: Path
) -> None:
    cwd = _dir(tmp_path, "repo")
    register_agent(db_conn, agent_cwd=cwd)
    purge_agent(db_conn, target_cwd=cwd, confirm=True)

    with pytest.raises(ValueError, match="agent_unpurge"):
        start_session(db_conn, agent_cwd=cwd, limit=10)
