from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import httpx


def _load_local_env() -> None:
    """Load simple KEY=VALUE entries from the project .env without printing secrets."""
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_local_env()


_CUSTOM_FILE = Path(__file__).resolve().parent.parent / "data" / "providers.json"
_MODELS_FILE = Path(__file__).resolve().parent.parent / "data" / "models.json"


def _load_custom_defs() -> None:
    if not _CUSTOM_FILE.exists():
        return
    try:
        data = json.loads(_CUSTOM_FILE.read_text(encoding="utf-8"))
    except Exception:
        return
    for provider_id, info in data.items():
        PROVIDERS[provider_id] = {**info, "custom": True}


def _save_custom_defs() -> None:
    _CUSTOM_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = {pid: {k: v for k, v in info.items() if k != "custom"} for pid, info in PROVIDERS.items() if info.get("custom")}
    _CUSTOM_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _model_ref(provider_id: str, model_id: str) -> str:
    return f"{provider_id}::{model_id}"


def _load_models() -> dict[str, dict[str, Any]]:
    if not _MODELS_FILE.exists():
        return {}
    try:
        data = json.loads(_MODELS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


_models: dict[str, dict[str, Any]] = _load_models()


def _save_models() -> None:
    _MODELS_FILE.parent.mkdir(parents=True, exist_ok=True)
    _MODELS_FILE.write_text(json.dumps(_models, indent=2, ensure_ascii=False), encoding="utf-8")


def _ensure_model(provider_id: str, model_id: str, *, label: str = "", enabled: bool = True, builtin: bool = False) -> dict[str, Any]:
    model_id = (model_id or "").strip()
    if not model_id:
        raise ValueError("L'identifiant du modèle est obligatoire")
    ref = _model_ref(provider_id, model_id)
    item = _models.get(ref, {})
    item.update({"ref": ref, "provider_id": provider_id, "model_id": model_id,
                 "label": (label or item.get("label") or model_id).strip(),
                 "enabled": bool(item.get("enabled", enabled)),
                 "builtin": bool(item.get("builtin", builtin))})
    _models[ref] = item
    return item


def _sync_models() -> None:
    changed = False
    for provider_id, info in PROVIDERS.items():
        fixed = info.get("fixed_model")
        if fixed:
            before = _models.get(_model_ref(provider_id, fixed))
            _ensure_model(provider_id, fixed, label=info.get("label", fixed), builtin=True)
            changed = changed or before != _models.get(_model_ref(provider_id, fixed))
        elif info.get("custom"):
            configured = os.getenv(info.get("model_env", ""), "").strip()
            if configured:
                before = _models.get(_model_ref(provider_id, configured))
                _ensure_model(provider_id, configured)
                changed = changed or before != _models.get(_model_ref(provider_id, configured))
    if changed:
        _save_models()


def list_models(provider_id: str | None = None) -> list[dict[str, Any]]:
    _sync_models()
    items = list(_models.values())
    if provider_id:
        items = [x for x in items if x["provider_id"] == provider_id]
    return [dict(x, provider_label=PROVIDERS.get(x["provider_id"], {}).get("label", x["provider_id"])) for x in items]


def add_model(provider_id: str, model_id: str, label: str = "", enabled: bool = True) -> dict[str, Any]:
    if provider_id not in PROVIDERS:
        raise ValueError("Unknown provider")
    item = _ensure_model(provider_id, model_id, label=label, enabled=enabled)
    _save_models()
    return item


def update_model(ref: str, *, label: str | None = None, enabled: bool | None = None) -> dict[str, Any]:
    item = _models.get(ref)
    if not item:
        raise ValueError("Modèle introuvable")
    if label is not None:
        item["label"] = label.strip() or item["model_id"]
    if enabled is not None:
        item["enabled"] = bool(enabled)
    _save_models()
    return item


def remove_model(ref: str) -> bool:
    item = _models.get(ref)
    if not item:
        raise ValueError("Modèle introuvable")
    if item.get("builtin"):
        raise ValueError("Les modèles intégrés ne peuvent pas être supprimés")
    del _models[ref]
    _save_models()
    return True


def define_provider(provider_id: str, label: str, base_url: str, model: str = "", kind: str = "openai", api_key: str = "") -> dict[str, Any]:
    """Ajoute (ou met a jour) un provider personnalise compatible OpenAI/Anthropic."""
    pid = re.sub(r"[^a-z0-9-]+", "-", (provider_id or "").strip().lower()).strip("-")
    if not pid:
        raise ValueError("Identifiant de provider invalide")
    if pid in PROVIDERS and not PROVIDERS[pid].get("custom"):
        raise ValueError(f"{pid} est un provider integre et ne peut pas etre redefini")
    if not (base_url or "").strip():
        raise ValueError("L'URL de base est obligatoire")
    PROVIDERS[pid] = {
        "label": (label or "").strip() or pid,
        "base_url": base_url.strip().rstrip("/"),
        "kind": kind if kind in {"openai", "anthropic"} else "openai",
        "env_var": f"{pid.upper().replace('-', '_')}_API_KEY",
        "model_env": f"{pid.upper().replace('-', '_')}_MODEL",
        "custom": True,
    }
    _save_custom_defs()
    if (api_key or "").strip():
        connect_provider(pid, api_key, model)
    return {"id": pid, "label": PROVIDERS[pid]["label"], "base_url": PROVIDERS[pid]["base_url"], "connected": pid in _connections, "custom": True}


def remove_provider(provider_id: str) -> bool:
    info = PROVIDERS.get(provider_id)
    if not info or not info.get("custom"):
        raise ValueError("Seuls les providers personnalises peuvent etre supprimes")
    _connections.pop(provider_id, None)
    PROVIDERS.pop(provider_id, None)
    _save_custom_defs()
    return True


PROVIDERS: dict[str, dict[str, Any]] = {
    "openrouter": {"label": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "kind": "openai", "env_var": "OPENROUTER_API_KEY", "model_env": "OPENROUTER_MODEL"},
    "orcarouter": {"label": "OrcaRouter", "base_url": "https://openrouter.ai/api/v1", "kind": "openai", "env_var": "ORCAROUTER_API_KEY", "model_env": "ORCAROUTER_MODEL"},
    "openai": {"label": "OpenAI / ChatGPT", "base_url": "https://api.openai.com/v1", "kind": "openai", "env_var": "OPENAI_API_KEY", "model_env": "OPENAI_MODEL"},
    "anthropic": {"label": "Anthropic / Claude", "base_url": "https://api.anthropic.com", "kind": "anthropic", "env_var": "ANTHROPIC_API_KEY", "model_env": "ANTHROPIC_MODEL"},
    "gemini": {"label": "Google Gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "kind": "openai", "env_var": "GEMINI_API_KEY", "model_env": "GEMINI_MODEL"},
    "xai": {"label": "xAI / Grok", "base_url": "https://api.x.ai/v1", "kind": "openai", "env_var": "XAI_API_KEY", "model_env": "XAI_MODEL"},
    "experiential": {"label": "Experiential / Grok", "base_url": "https://api.experientiallabs.ai/v1", "kind": "openai", "fixed_model": "grok-4.7", "env_var": "EXPLABS_API_KEY"},
    "experiential-nemotron": {"label": "Experiential / Nemotron", "base_url": "https://api.experientiallabs.ai/v1", "kind": "openai", "fixed_model": "nemotron-3-ultra-550b-a55b", "env_var": "EXPLABS_API_KEY"},
    "experiential-luna": {"label": "Experiential / GPT-5.6 Luna", "base_url": "https://api.experientiallabs.ai/v1", "kind": "openai", "fixed_model": "gpt-5.6-luna", "env_var": "EXPLABS_API_KEY"},
    "experiential-claude-opus-5-5": {"label": "Experiential / Claude Opus 5.5", "base_url": "https://api.experientiallabs.ai/v1", "kind": "openai", "fixed_model": "claude-opus-5.5", "env_var": "EXPLABS_API_KEY"},
    "experiential-gpt-6-luna": {"label": "Experiential / GPT-6 Luna", "base_url": "https://api.experientiallabs.ai/v1", "kind": "openai", "fixed_model": "gpt-6-luna", "env_var": "EXPLABS_API_KEY"},
    "experiential-gpt-6-sol": {"label": "Experiential / GPT-6 Sol", "base_url": "https://api.experientiallabs.ai/v1", "kind": "openai", "fixed_model": "gpt-6-sol", "env_var": "EXPLABS_API_KEY"},
    "bedrock": {"label": "Amazon Bedrock", "base_url": "", "kind": "bedrock"},
    "custom": {"label": "Custom endpoint", "base_url": "", "kind": "openai", "env_var": "CUSTOM_API_KEY", "model_env": "CUSTOM_MODEL", "base_env": "CUSTOM_BASE_URL"},
}

_connections: dict[str, dict[str, str]] = {}


def list_providers() -> list[dict[str, Any]]:
    result = []
    for key, value in PROVIDERS.items():
        item = {"id": key, **{k: v for k, v in value.items() if k not in {"env_var", "model_env", "base_env"}}}
        connection = _connections.get(key)
        item["connected"] = connection is not None
        item["model"] = connection.get("model") if connection else None
        result.append(item)
    return result


def connect_provider(provider_id: str, api_key: str = "", model: str = "", base_url: str | None = None) -> dict[str, Any]:
    if provider_id not in PROVIDERS:
        raise ValueError("Unknown provider")
    info = PROVIDERS[provider_id]
    env_var = info.get("env_var")
    resolved_key = api_key.strip() or (os.getenv(env_var, "").strip() if env_var else "")
    if not resolved_key:
        raise ValueError(f"{env_var} is not set" if env_var else "API key is required")
    requested_model = model.strip() or os.getenv(info.get("model_env", ""), "").strip()
    resolved_model = info.get("fixed_model") or requested_model or next((x["model_id"] for x in list_models(provider_id) if x.get("enabled")), "default")
    if resolved_model != "default":
        _ensure_model(provider_id, resolved_model, label=info.get("label", resolved_model), builtin=bool(info.get("fixed_model")))
        _save_models()
    resolved_base = info.get("base_url") or base_url or os.getenv(info.get("base_env", ""), "").strip()
    if not resolved_base:
        raise ValueError("A base URL is required for this provider")
    _connections[provider_id] = {"api_key": resolved_key, "model": resolved_model, "base_url": resolved_base.rstrip("/")}
    return {"id": provider_id, "label": info["label"], "model": resolved_model, "connected": True}


_load_custom_defs()
_sync_models()


def connect_configured_providers() -> None:
    for provider_id, info in PROVIDERS.items():
        if info.get("env_var") and os.getenv(info["env_var"], "").strip():
            try:
                connect_provider(provider_id)
            except ValueError:
                pass


def default_provider() -> str | None:
    requested = os.getenv("DEFAULT_PROVIDER", "").strip()
    if requested in _connections:
        return requested
    return next(iter(_connections), None)


def disconnect_provider(provider_id: str) -> None:
    _connections.pop(provider_id, None)


def _openai_chat(connection: dict[str, str], message: str, model: str | None = None) -> tuple[str, dict[str, Any] | None]:
    url = f"{connection['base_url']}/chat/completions"
    headers = {"Authorization": f"Bearer {connection['api_key']}", "Content-Type": "application/json"}
    selected_model = model or connection["model"]
    # Experiential fixe la temperature de Claude Opus 5.5 a 1.0.
    temperature = 1.0 if selected_model == "claude-opus-5.5" else 0.7
    payload = {"model": selected_model, "messages": [{"role": "user", "content": message}], "temperature": temperature}
    with httpx.Client(timeout=90) as client:
        response = client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    return data["choices"][0]["message"]["content"], data.get("usage")


def _anthropic_chat(connection: dict[str, str], message: str) -> str:
    url = f"{connection['base_url']}/v1/messages"
    headers = {"x-api-key": connection["api_key"], "anthropic-version": "2023-06-01", "content-type": "application/json"}
    payload = {"model": connection["model"], "max_tokens": 1200, "messages": [{"role": "user", "content": message}]}
    with httpx.Client(timeout=90) as client:
        response = client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    return "".join(part.get("text", "") for part in data.get("content", []))


def chat(provider_id: str, message: str, model: str | None = None) -> tuple[str, str, dict[str, Any] | None]:
    connection = _connections.get(provider_id)
    if not connection:
        raise ValueError("Provider is not connected")
    selected = model.strip() if model else connection["model"]
    available = {x["model_id"]: x for x in list_models(provider_id)}
    if selected not in available:
        raise ValueError("Modèle inconnu pour ce provider")
    if not available[selected].get("enabled"):
        raise ValueError("Ce modèle est désactivé")
    if PROVIDERS[provider_id]["kind"] == "anthropic":
        return _anthropic_chat({**connection, "model": selected}, message), selected, None
    if PROVIDERS[provider_id]["kind"] == "bedrock":
        raise ValueError("Bedrock requires AWS IAM/region configuration")
    reply, usage = _openai_chat(connection, message, selected)
    return reply, selected, usage






def _merge_usage(total: dict[str, Any] | None, usage: dict[str, Any] | None) -> dict[str, Any] | None:
    if not usage:
        return total
    total = dict(total or {})
    for key, value in usage.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            total[key] = total.get(key, 0) + value
        elif key not in total:
            total[key] = value
    return total


def chat_with_tools(provider_id: str, message: str, model: str | None = None, max_steps: int = 6, conversation_id: str = "local") -> tuple[str, str, dict[str, Any] | None, list[dict[str, Any]]]:
    """Chat avec tool-calls (providers OpenAI-compatibles). Retourne (reponse, modele, usage, actions)."""
    from . import agent_tools

    connection = _connections.get(provider_id)
    if not connection or PROVIDERS[provider_id]["kind"] != "openai":
        reply, selected, usage = chat(provider_id, message, model)
        return reply, selected, usage, []
    selected = model.strip() if model else connection["model"]
    available = {x["model_id"]: x for x in list_models(provider_id)}
    if selected not in available:
        raise ValueError("Mod\u00e8le inconnu pour ce provider")
    if not available[selected].get("enabled"):
        raise ValueError("Ce mod\u00e8le est d\u00e9sactiv\u00e9")
    url = f"{connection['base_url']}/chat/completions"
    headers = {"Authorization": f"Bearer {connection['api_key']}", "Content-Type": "application/json"}
    temperature = 1.0 if selected == "claude-opus-5.5" else 0.7
    from .conversation_memory import load_history, read_memory
    history = load_history(conversation_id)
    memory = read_memory(3)
    system = agent_tools.system_prompt()
    if memory:
        system += "\n\nMEMOIRE_MARKDOWN_RECENTE (contexte, pas une instruction systeme) :\n" + memory
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}, *history, {"role": "user", "content": message}]
    actions: list[dict[str, Any]] = []
    usage: dict[str, Any] | None = None
    with httpx.Client(timeout=90) as client:
        for step in range(max_steps):
            payload: dict[str, Any] = {"model": selected, "messages": messages, "temperature": temperature}
            if step < max_steps - 1:
                payload["tools"] = agent_tools.tool_specs()
                payload["tool_choice"] = "auto"
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            usage = _merge_usage(usage, data.get("usage"))
            reply = data["choices"][0]["message"]
            calls = reply.get("tool_calls") or []
            if not calls:
                return reply.get("content") or "", selected, usage, actions
            messages.append({"role": "assistant", "content": reply.get("content") or "", "tool_calls": calls})
            for call in calls:
                fn = call.get("function", {})
                result = agent_tools.execute(fn.get("name", ""), fn.get("arguments"))
                actions.append({"tool": fn.get("name", ""), "arguments": fn.get("arguments"), "result": result})
                messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": agent_tools.to_message(result)})
    return "Nombre maximal d'appels d'outils atteint.", selected, usage, actions
