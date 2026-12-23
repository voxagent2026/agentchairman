"""Logs persistants et monitoring local du runtime."""
from __future__ import annotations
import json, logging, re, traceback
from datetime import datetime, timezone
from .database import connection

_logger = logging.getLogger("agent_chairman")
_SECRET = re.compile(r"(?i)(api[_-]?key|authorization|bearer|token|secret|password)([=: ]+)([^,;\s]+)")

def sanitize(value: object) -> str:
    text = str(value or "")
    return _SECRET.sub(r"\1\2***", text)[:8000]

def log_event(level: str, event: str, message: str, *, session_id: str = "", provider: str = "", model: str = "", phase: str = "", details: object = None) -> None:
    level = level.upper()
    safe = sanitize(message)
    detail_text = sanitize(json.dumps(details, ensure_ascii=True, default=str)) if details is not None else ""
    try:
        with connection() as db:
            db.execute("INSERT INTO runtime_logs(level,event,message,session_id,provider,model,phase,details) VALUES(?,?,?,?,?,?,?,?)", (level,event,safe,session_id,provider,model,phase,detail_text))
    except Exception:
        pass
    getattr(_logger, level.lower(), _logger.info)("[%s] %s", event, safe)

def exception(event: str, exc: BaseException, **ctx: str) -> None:
    log_event("ERROR", event, str(exc), details={"type": type(exc).__name__, "traceback": traceback.format_exc(), **ctx}, **ctx)

def recent(limit: int = 100, level: str | None = None) -> list[dict]:
    limit = max(1, min(int(limit), 500))
    with connection() as db:
        if level:
            rows=db.execute("SELECT * FROM runtime_logs WHERE level=? ORDER BY id DESC LIMIT ?", (level.upper(),limit)).fetchall()
        else:
            rows=db.execute("SELECT * FROM runtime_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(row) for row in rows]

def summary() -> dict:
    with connection() as db:
        total=db.execute("SELECT COUNT(*) c FROM runtime_logs").fetchone()["c"]
        errors=db.execute("SELECT COUNT(*) c FROM runtime_logs WHERE level='ERROR'").fetchone()["c"]
        warnings=db.execute("SELECT COUNT(*) c FROM runtime_logs WHERE level='WARNING'").fetchone()["c"]
        last=db.execute("SELECT created_at FROM runtime_logs ORDER BY id DESC LIMIT 1").fetchone()
    return {"total": total, "errors": errors, "warnings": warnings, "last_event": last["created_at"] if last else None, "checked_at": datetime.now(timezone.utc).isoformat()}
