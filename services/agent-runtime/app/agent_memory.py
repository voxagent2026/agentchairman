"""Memoires persistantes privees et partagees des equipes IA."""
from __future__ import annotations

from datetime import datetime, timezone
from .database import connection

MAX_MEMORY_CHARS = 24000

def _key(owner_type: str, owner_id: str) -> str:
    return f"{owner_type}:{owner_id}"[:240]

def read(owner_type: str, owner_id: str, limit: int = MAX_MEMORY_CHARS) -> str:
    with connection() as db:
        row = db.execute("SELECT content FROM agent_memories WHERE memory_key = ?", (_key(owner_type, owner_id),)).fetchone()
    return (row["content"] if row else "")[-limit:]

def append(owner_type: str, owner_id: str, entry: str) -> str:
    entry = entry.strip()
    if not entry:
        return read(owner_type, owner_id)
    now = datetime.now(timezone.utc).isoformat()
    with connection() as db:
        key = _key(owner_type, owner_id)
        row = db.execute("SELECT content FROM agent_memories WHERE memory_key = ?", (key,)).fetchone()
        content = ((row["content"] if row else "") + f"\n[{now}] {entry[:8000]}").strip()[-MAX_MEMORY_CHARS:]
        db.execute("INSERT INTO agent_memories(memory_key, owner_type, owner_id, content, updated_at) VALUES (?, ?, ?, ?, ?) ON CONFLICT(memory_key) DO UPDATE SET content=excluded.content, updated_at=excluded.updated_at", (key, owner_type, owner_id, content, now))
    return content

def write(owner_type: str, owner_id: str, content: str) -> str:
    with connection() as db:
        now = datetime.now(timezone.utc).isoformat()
        db.execute("INSERT INTO agent_memories(memory_key, owner_type, owner_id, content, updated_at) VALUES (?, ?, ?, ?, ?) ON CONFLICT(memory_key) DO UPDATE SET content=excluded.content, updated_at=excluded.updated_at", (_key(owner_type, owner_id), owner_type, owner_id, content[-MAX_MEMORY_CHARS:], now))
    return content[-MAX_MEMORY_CHARS:]

def list_memories(owner_type: str | None = None) -> list[dict]:
    with connection() as db:
        if owner_type:
            rows = db.execute("SELECT owner_type, owner_id, content, updated_at FROM agent_memories WHERE owner_type = ? ORDER BY updated_at DESC", (owner_type,)).fetchall()
        else:
            rows = db.execute("SELECT owner_type, owner_id, content, updated_at FROM agent_memories ORDER BY updated_at DESC").fetchall()
    return [dict(row) for row in rows]
