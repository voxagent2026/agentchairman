"""Orchestration multi-agents.

Trois modeles discutent comme dans un chat, posent des questions,
etablissent ensemble un plan commun, puis se repartissent les taches
pour realiser le projet.

Texte ASCII uniquement (pas d'accents) pour eviter tout probleme d'encodage.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from . import agent_memory, observability, providers
from .database import connection
from .settings import settings

TEAM_SIZE = 3          # maximum de modeles qui discutent
MIN_TEAM_MODELS = 2    # minimum requis pour demarrer
CHAT_ROUNDS = 3        # tours de discussion apres la presentation
MAX_CHARS = 8000       # taille max d'un message conserve


@dataclass
class Session:
    id: str
    brief: str
    models: list[dict[str, str]]
    status: str = "queued"
    phase: str = "initialisation"
    transcript: list[dict[str, Any]] = field(default_factory=list)
    plan: str | None = None
    tasks: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    pause_event: threading.Event = field(default_factory=threading.Event, repr=False)
    stop_event: threading.Event = field(default_factory=threading.Event, repr=False)
    thread: threading.Thread | None = field(default=None, repr=False)
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    failed_models: set[str] = field(default_factory=set, repr=False)
    failover_count: int = 0


_SESSIONS: dict[str, Session] = {}
_LOCK = threading.RLock()


# --------------------------------------------------------------------------
# Selection des modeles
# --------------------------------------------------------------------------
def _available_models() -> list[dict[str, str]]:
    """Liste, dans l'ordre, tous les modeles actifs des providers connectes."""
    found: list[dict[str, str]] = []
    for provider in providers.list_providers():
        if not provider.get("connected"):
            continue
        provider_id = provider.get("id", "")
        label = provider.get("label") or provider_id
        for model in providers.list_models(provider_id):
            if model.get("enabled") is False:
                continue
            found.append({"provider": provider_id, "provider_label": label, "model": model.get("model_id", "")})
    return found


def _choose_models(requested: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    """Prend les trois premiers modeles disponibles, sans role predefini."""
    if requested:
        picked = []
        for item in requested[:TEAM_SIZE]:
            provider_id = str(item.get("provider", "")).strip()
            model_id = str(item.get("model", "")).strip()
            if not provider_id or not model_id:
                continue
            picked.append({"provider": provider_id, "provider_label": provider_id, "model": model_id})
    else:
        picked = _available_models()[:TEAM_SIZE]

    if len(picked) < MIN_TEAM_MODELS:
        raise ValueError(
            "Il faut au moins %d modeles connectes pour lancer une equipe (trouves : %d)"
            % (MIN_TEAM_MODELS, len(picked))
        )
    for index, model in enumerate(picked):
        model["name"] = "Modele %d" % (index + 1)
    return picked


# --------------------------------------------------------------------------
# Memoires (privee + commune)
# --------------------------------------------------------------------------
def _memory_id(model: dict[str, str]) -> str:
    return "%s::%s" % (model.get("provider"), model.get("model") or "default")


def _memory_context(session: Session, model: dict[str, str]) -> str:
    private = agent_memory.read("agent", _memory_id(model), 8000)
    shared = agent_memory.read("team", session.id, 12000)
    return (
        "\n\nMEMOIRE PRIVEE DE TON MODELE :\n" + (private or "(aucun souvenir pour le moment)")
        + "\n\nMEMOIRE COMMUNE DE L EQUIPE :\n" + (shared or "(aucune decision partagee pour le moment)")
        + "\n\nUtilise ces memoires comme contexte. Corrige-les si necessaire. "
          "Ne revele jamais de cle API ni de secret."
    )


def _wait(session: Session) -> bool:
    while session.pause_event.is_set() and not session.stop_event.is_set():
        time.sleep(0.1)
    return not session.stop_event.is_set()


def _model_key(model: dict[str, str]) -> str:
    return "%s::%s" % (model.get("provider", ""), model.get("model", ""))


def _fallbacks(session: Session, current: dict[str, str]) -> list[dict[str, str]]:
    current_key = _model_key(current)
    known = {_model_key(item) for item in session.models}
    candidates = []
    for item in _available_models():
        key = _model_key(item)
        if key == current_key or key in session.failed_models:
            continue
        item = dict(item)
        item["name"] = current.get("name", "Modele")
        candidates.append(item)
    # Prefer a model not already assigned to another seat.
    return sorted(candidates, key=lambda item: _model_key(item) in known)


def _call_once(session: Session, model: dict[str, str], prompt: str) -> str:
    observability.log_event("INFO", "model_call_start", "Appel du modele", session_id=session.id, provider=model.get("provider", ""), model=model.get("model", ""), phase=session.phase)
    reply, _used, _usage = providers.chat(model["provider"], prompt + _memory_context(session, model), model.get("model") or None)
    if not reply or not reply.strip():
        raise RuntimeError("Le modele a renvoye une reponse vide")
    observability.log_event("INFO", "model_call_success", "Reponse recue", session_id=session.id, provider=model.get("provider", ""), model=model.get("model", ""), phase=session.phase)
    return reply.strip()[:MAX_CHARS]


def _call(session: Session, model: dict[str, str], prompt: str) -> str:
    if not _wait(session):
        raise RuntimeError("Session arretee par l'utilisateur")
    attempts = [model]
    if settings.auto_model_failover:
        attempts += _fallbacks(session, model)
    last_exc: Exception | None = None
    for attempt_index, candidate in enumerate(attempts):
        if not _wait(session):
            raise RuntimeError("Session arretee par l'utilisateur")
        try:
            reply = _call_once(session, candidate, prompt)
            if candidate is not model:
                old = _model_key(model)
                model.update(candidate)
                session.failed_models.discard(_model_key(model))
                session.failover_count += 1
                observability.log_event("WARNING", "model_failover", "Basculement automatique %s -> %s" % (old, _model_key(model)), session_id=session.id, provider=model.get("provider", ""), model=model.get("model", ""), phase=session.phase)
                with session.lock:
                    session.transcript.append({"model": model.get("name", "Modele"), "agent": model.get("name", "Modele"), "provider": "systeme", "model_id": None, "kind": "failover", "content": "Basculement automatique vers %s / %s" % (model.get("provider"), model.get("model")), "at": time.time()})
            return reply
        except Exception as exc:
            last_exc = exc
            session.failed_models.add(_model_key(candidate))
            observability.exception("model_call_error", exc, session_id=session.id, provider=candidate.get("provider", ""), model=candidate.get("model", ""), phase=session.phase)
            if attempt_index + 1 < len(attempts):
                next_model = attempts[attempt_index + 1]
                observability.log_event("WARNING", "model_failover_attempt", "Modele indisponible, tentative sur %s / %s" % (next_model.get("provider"), next_model.get("model")), session_id=session.id, provider=candidate.get("provider", ""), model=candidate.get("model", ""), phase=session.phase)
                continue
    raise RuntimeError("Erreur provider=%s modele=%s phase=%s: %s" % (model.get("provider"), model.get("model"), session.phase, str(last_exc)[:350])) from last_exc


def _add(session: Session, model: dict[str, str], kind: str, content: str) -> None:
    """Ajoute un message au fil de discussion et alimente les deux memoires."""
    entry = {
        "model": model["name"],
        "agent": model["name"],
        "provider": model.get("provider_label") or model.get("provider"),
        "model_id": model.get("model"),
        "kind": kind,
        "content": content,
        "at": time.time(),
    }
    with session.lock:
        session.transcript.append(entry)
    text = "%s de %s : %s" % (kind, model["name"], content[:3500])
    agent_memory.append("agent", _memory_id(model), text)
    agent_memory.append("team", session.id, text)


def _conversation(session: Session) -> str:
    with session.lock:
        return "\n\n".join("[%s] %s" % (item["model"], item["content"]) for item in session.transcript if item.get("kind") != "instruction")


# --------------------------------------------------------------------------
# Deroulement
# --------------------------------------------------------------------------
def _run(session: Session) -> None:
    observability.log_event("INFO", "team_start", "Session equipe demarree", session_id=session.id, phase=session.phase)
    try:
        with session.lock:
            session.status = "running"
            session.phase = "presentation"
        names = ", ".join(m["name"] for m in session.models)

        # 1. Chaque modele se presente et pose ses questions.
        for model in session.models:
            prompt = (
                "Tu es %s, l'un des trois modeles de l'equipe (%s).\n"
                "Besoin de l'utilisateur :\n%s\n\n"
                "Presente-toi en une phrase, explique ta comprehension du besoin, "
                "puis pose 2 ou 3 questions aux autres modeles pour lever les ambiguites."
                % (model["name"], names, session.brief)
            )
            _add(session, model, "message", _call(session, model, prompt))

        # 2. Discussion : chaque modele reagit aux autres et approfondit.
        for round_index in range(CHAT_ROUNDS):
            with session.lock:
                session.phase = "discussion (%d/%d)" % (round_index + 1, CHAT_ROUNDS)
            for model in session.models:
                prompt = (
                    "Tu es %s dans une equipe de trois modeles qui collaborent.\n"
                    "Besoin : %s\n\n"
                    "Voici la discussion jusqu'ici :\n%s\n\n"
                    "Reponds aux autres modeles, pose des questions precises, "
                    "apporte des elements nouveaux. Ne te contente pas de repeter."
                    % (model["name"], session.brief, _conversation(session))
                )
                _add(session, model, "message", _call(session, model, prompt))

        # 3. Plan commun : les trois modeles etablissent ensemble le plan.
        with session.lock:
            session.phase = "plan commun"
        for model in session.models:
            prompt = (
                "Tu es %s. Ensemble, les trois modeles doivent etablir UN plan commun pour :\n%s\n\n"
                "Discussion :\n%s\n\n"
                "Redige ta proposition de plan en francais, sans accents, avec les parties : "
                "objectif, perimetre, etapes, taches, risques. "
                "Precise ce qui doit etre valide par l'utilisateur."
                % (model["name"], session.brief, _conversation(session))
            )
            _add(session, model, "proposition", _call(session, model, prompt))

        # Fusion : le dernier modele consolide les trois propositions.
        with session.lock:
            session.phase = "fusion du plan"
        merger = session.models[-1]
        fusion_prompt = (
            "Tu es %s. Voici les propositions de plan des trois modeles :\n%s\n\n"
            "Fusionne-les en UN seul plan commun, clair et complet, en francais sans accents, "
            "avec les parties : objectif, perimetre, etapes, taches, risques."
            % (merger["name"], _conversation(session))
        )
        plan = _call(session, merger, fusion_prompt)
        _add(session, merger, "plan", plan)

        # 4. Repartition des taches entre les trois modeles.
        with session.lock:
            session.phase = "repartition des taches"
        tasks = _distribute(session, merger, plan)
        with session.lock:
            session.plan = plan
            session.tasks = tasks
            session.phase = "plan et taches prets"
            session.status = "awaiting_user"
    except Exception as exc:  # noqa: BLE001
        observability.exception("team_error", exc, session_id=session.id, phase=session.phase)
        with session.lock:
            session.error = str(exc)[:500]
            session.status = "stopped" if session.stop_event.is_set() else "error"
            session.phase = "termine avec erreur"
            session.transcript.append({"model": "systeme", "agent": "systeme", "provider": "local", "model_id": None, "kind": "error", "content": session.error, "at": time.time()})


def _distribute(session: Session, model: dict[str, str], plan: str) -> list[dict[str, Any]]:
    """Repartit les taches entre les modeles de l'equipe (sortie JSON)."""
    names = [m["name"] for m in session.models]
    prompt = (
        "Tu es %s. Voici le plan commun :\n%s\n\n"
        "Repartis les taches entre les modeles de l'equipe : %s.\n"
        "Reponds UNIQUEMENT par du JSON valide, sans texte autour, au format :\n"
        '{"taches":[{"titre":"...","description":"...","responsable":"Modele 1",'
        '"dependances":"...","validation":"..."}]}\n'
        "Le champ responsable doit valoir exactement l'un de ces noms : %s."
        % (model["name"], plan, ", ".join(names), ", ".join(names))
    )
    raw = _call(session, model, prompt)
    tasks = _parse_tasks(raw, names)
    with session.lock:
        session.transcript.append({
            "model": model["name"], "agent": model["name"],
            "provider": model.get("provider_label") or model.get("provider"),
            "model_id": model.get("model"), "kind": "repartition",
            "content": raw, "at": time.time(),
        })
    agent_memory.append("team", session.id, "Repartition des taches : " + raw[:3500])
    return tasks


def _parse_tasks(raw: str, names: list[str]) -> list[dict[str, Any]]:
    text = raw.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start:end + 1]
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return []
    items = data.get("taches") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    result: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        owner = str(item.get("responsable", "")).strip()
        if owner not in names:
            owner = names[0] if names else owner
        result.append({
            "titre": str(item.get("titre", "")).strip()[:200],
            "description": str(item.get("description", "")).strip()[:800],
            "responsable": owner,
            "dependances": str(item.get("dependances", "")).strip()[:300],
            "validation": str(item.get("validation", "")).strip()[:300],
            "statut": "a_faire",
        })
    return result


# --------------------------------------------------------------------------
# API publique
# --------------------------------------------------------------------------
def create_session(brief: str, models: list[dict[str, str]] | None = None) -> dict[str, Any]:
    if len(brief.strip()) < 10:
        raise ValueError("Le besoin doit contenir au moins 10 caracteres")
    team = _choose_models(models)
    session = Session(uuid.uuid4().hex[:12], brief.strip(), team)
    with _LOCK:
        _SESSIONS[session.id] = session
    session.thread = threading.Thread(target=_run, args=(session,), daemon=True, name="agent-team-%s" % session.id)
    session.thread.start()
    observability.log_event("INFO", "team_queued", "Session equipe mise en file", session_id=session.id, phase=session.phase)
    return snapshot(session)


def artifact_context(session_id: str) -> dict[str, Any]:
    """Retourne le contexte de travail de l'equipe pour produire un artefact."""
    session = get_session(session_id)
    with session.lock:
        return {
            "brief": session.brief,
            "plan": session.plan or "",
            "tasks": list(session.tasks),
            "transcript": list(session.transcript),
            "models": list(session.models),
        }


def get_session(session_id: str) -> Session:
    with _LOCK:
        if session_id not in _SESSIONS:
            raise KeyError("Session introuvable")
        return _SESSIONS[session_id]


def control(session_id: str, action: str, instruction: str = "") -> dict[str, Any]:
    session = get_session(session_id)
    action = action.strip().lower()
    with session.lock:
        if action == "pause":
            session.pause_event.set()
            session.status = "paused"
        elif action == "resume":
            session.pause_event.clear()
            session.status = "running"
        elif action == "stop":
            session.stop_event.set()
            session.pause_event.clear()
            session.status = "stopping"
        elif action == "instruct":
            if len(instruction.strip()) < 2:
                raise ValueError("Instruction utilisateur vide")
            session.transcript.append({
                "model": "utilisateur", "agent": "utilisateur", "provider": "local",
                "model_id": None, "kind": "instruction",
                "content": instruction.strip()[:4000], "at": time.time(),
            })
        else:
            raise ValueError("Action inconnue : pause, resume, stop ou instruct")
    return snapshot(session)


def snapshot(session: Session) -> dict[str, Any]:
    with session.lock:
        result = {
            "id": session.id,
            "brief": session.brief,
            "models": session.models,
            "agents": session.models,
            "status": session.status,
            "phase": session.phase,
            "transcript": list(session.transcript),
            "plan": session.plan,
            "tasks": list(session.tasks),
            "error": session.error,
            "failover_count": session.failover_count,
            "auto_model_failover": settings.auto_model_failover,
            "created_at": session.created_at,
            "memory": {
                "private": {m["name"]: agent_memory.read("agent", _memory_id(m), 1200) for m in session.models},
                "shared": agent_memory.read("team", session.id, 3000),
            },
        }
    _persist_session(result)
    return result


def _persist_session(item: dict[str, Any]) -> None:
    # Le payload est interne au runtime : aucune cle/token n'y est ajoutee.
    import json
    with connection() as db:
        db.execute(
            """INSERT INTO team_sessions(session_id, brief, status, phase, created_at, updated_at, payload)
               VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
               ON CONFLICT(session_id) DO UPDATE SET brief=excluded.brief, status=excluded.status,
               phase=excluded.phase, created_at=excluded.created_at, updated_at=CURRENT_TIMESTAMP, payload=excluded.payload""",
            (item["id"], item["brief"], item["status"], item["phase"], item["created_at"], json.dumps(item, ensure_ascii=False)),
        )


def _load_persisted_sessions() -> None:
    import json
    with connection() as db:
        rows = db.execute("SELECT payload FROM team_sessions ORDER BY created_at ASC").fetchall()
    for row in rows:
        try:
            item = json.loads(row[0])
            models = item.get("models") or item.get("agents") or []
            session = Session(item["id"], item.get("brief", ""), models)
            session.status = item.get("status", "stopped")
            session.phase = item.get("phase", "historique")
            session.transcript = item.get("transcript", [])
            session.plan = item.get("plan")
            session.tasks = item.get("tasks", [])
            session.error = item.get("error")
            session.created_at = item.get("created_at", session.created_at)
            session.failover_count = int(item.get("failover_count", 0) or 0)
            _SESSIONS[session.id] = session
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            continue


def list_sessions() -> list[dict[str, Any]]:
    with _LOCK:
        return sorted((snapshot(session) for session in _SESSIONS.values()), key=lambda item: item["created_at"], reverse=True)


_load_persisted_sessions()
