from __future__ import annotations

import json
import os
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Any

DATA = Path(__file__).resolve().parent.parent / "data" / "mcp_servers.json"
_LOCK = threading.RLock()
_SESSIONS: dict[str, subprocess.Popen[str]] = {}

def _load() -> list[dict[str, Any]]:
    if not DATA.exists(): return []
    try: return json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError): return []

def _save(items: list[dict[str, Any]]) -> None:
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

def list_servers() -> list[dict[str, Any]]:
    with _LOCK: return _load()

def add_server(name: str, transport: str, command: str = "", args: list[str] | None = None, url: str = "") -> dict[str, Any]:
    if transport not in {"stdio", "sse"}: raise ValueError("Transport MCP invalide")
    if transport == "stdio" and not command.strip(): raise ValueError("La commande est obligatoire pour un serveur stdio")
    if transport == "sse" and not url.strip(): raise ValueError("L'URL est obligatoire pour un serveur SSE")
    items = _load(); item = {"id": uuid.uuid4().hex[:12], "name": name.strip(), "transport": transport, "command": command.strip(), "args": args or [], "url": url.strip(), "connected": False, "tools": [], "enabled": False}
    items.append(item); _save(items); return item

def remove_server(server_id: str) -> bool:
    disconnect_server(server_id); items = [x for x in _load() if x["id"] != server_id]
    if len(items) == len(_load()): return False
    _save(items); return True

def set_enabled(server_id: str, enabled: bool) -> dict[str, Any]:
    items = _load()
    for item in items:
        if item["id"] == server_id: item["enabled"] = enabled; _save(items); return item
    raise ValueError("Serveur MCP introuvable")

def _find(server_id: str) -> dict[str, Any]:
    for item in _load():
        if item["id"] == server_id: return item
    raise ValueError("Serveur MCP introuvable")

def connect_server(server_id: str) -> dict[str, Any]:
    item = _find(server_id)
    if item["transport"] != "stdio": raise ValueError("Le transport SSE sera disponible dans une prochaine etape")
    if server_id in _SESSIONS: return item
    env = os.environ.copy()
    proc = subprocess.Popen([item["command"], *item["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    _SESSIONS[server_id] = proc
    request = {"jsonrpc":"2.0", "id":1, "method":"initialize", "params":{"protocolVersion":"2024-11-05", "capabilities":{}, "clientInfo":{"name":"Agent Chairman","version":"0.1"}}}
    proc.stdin.write(json.dumps(request)+"\n"); proc.stdin.flush()
    line = proc.stdout.readline()
    if not line: raise ValueError("Le serveur MCP n'a pas repondu a initialize")
    proc.stdin.write(json.dumps({"jsonrpc":"2.0","method":"notifications/initialized","params":{}})+"\n"); proc.stdin.flush()
    proc.stdin.write(json.dumps({"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}})+"\n"); proc.stdin.flush()
    tool_line = proc.stdout.readline(); tools = json.loads(tool_line).get("result", {}).get("tools", []) if tool_line else []
    items = _load()
    for current in items:
        if current["id"] == server_id: current.update({"connected": True, "tools": tools})
    _save(items); return next(x for x in items if x["id"] == server_id)

def disconnect_server(server_id: str) -> None:
    proc = _SESSIONS.pop(server_id, None)
    if proc:
        proc.terminate()
        try: proc.wait(timeout=2)
        except subprocess.TimeoutExpired: proc.kill()
    items = _load()
    for item in items:
        if item["id"] == server_id: item["connected"] = False
    _save(items)
