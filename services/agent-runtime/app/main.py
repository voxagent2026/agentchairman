import json
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .database import DB_PATH, init_db
from .conversation_memory import append_memory, append_turn, load_history
from . import agent_memory, observability
from .learning import fetch_url_text, learn_from_text, learn_with_model, list_learned_skills
from .orchestration import artifact_context
from .orchestration import control as control_agent_session, create_session as create_agent_session, get_session as get_agent_session, list_sessions as list_agent_sessions, snapshot as snapshot_agent_session
from .mcp_manager import add_server, connect_server, disconnect_server, list_servers, remove_server, set_enabled as set_mcp_enabled
from .security import LocalSecurityMiddleware
from .settings import settings
from .providers import add_model, chat as provider_chat, chat_with_tools, connect_configured_providers, connect_provider, default_provider, define_provider, disconnect_provider, list_models, list_providers, remove_model, remove_provider, update_model
from .skill_manager import connect_scm, import_skill, install_skill, list_skills, research_skills, scm_status, search_github, set_enabled
from .skill_authorizations import approve_request, list_requests, reject_request

BASE_DIR = Path(__file__).resolve().parent
init_db()
connect_configured_providers()
app = FastAPI(title="Agent Chairman", version="0.5.0")
# CORS ferme par defaut : seules les origines listees dans AGENT_ALLOWED_ORIGINS sont acceptees.
if settings.allowed_origins:
    app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["*"], allow_headers=["Content-Type", "X-Agent-Token"])
app.add_middleware(LocalSecurityMiddleware, settings=settings)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    conversation_id: str = "local"
    provider: str | None = None
    model: str | None = None

class ChatResponse(BaseModel):
    message: str
    conversation_id: str
    mode: str
    model: str
    usage: dict | None = None
    actions: list[dict] = Field(default_factory=list)

class SkillImportRequest(BaseModel):
    url: str = Field(min_length=2, max_length=500)
    name: str | None = Field(default=None, max_length=80)
    kind: str = "auto"

class SkillToggleRequest(BaseModel):
    enabled: bool

class ProviderConnectRequest(BaseModel):
    provider_id: str
    api_key: str = Field(default="", max_length=500)
    model: str = ""
    base_url: str | None = None

class SCMConnectRequest(BaseModel):
    provider: str
    token: str = Field(min_length=1, max_length=500)

class LearningRequest(BaseModel):
    source_type: str = "text"
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(min_length=10, max_length=200000)
    source_uri: str | None = None

class LearningAIRequest(BaseModel):
    source_type: str = "text"
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(default="", max_length=200000)
    source_uri: str | None = None
    provider: str | None = None

class ProviderDefineRequest(BaseModel):
    provider_id: str = Field(min_length=2, max_length=40)
    label: str = Field(min_length=1, max_length=60)
    base_url: str = Field(min_length=4, max_length=300)
    model: str = ""
    kind: str = "openai"
    api_key: str = Field(default="", max_length=500)


class ModelRequest(BaseModel):
    provider_id: str = Field(min_length=1, max_length=80)
    model_id: str = Field(min_length=1, max_length=160)
    label: str = Field(default="", max_length=160)
    enabled: bool = True


class ModelUpdateRequest(BaseModel):
    label: str | None = Field(default=None, max_length=160)
    enabled: bool | None = None


def _provider_error(exc: httpx.HTTPStatusError) -> HTTPException:
    """Conserve les erreurs utiles du provider (notamment 429/quota) sans exposer de secret."""
    status = exc.response.status_code
    detail = "Erreur du provider"
    try:
        payload = exc.response.json()
        detail = str(payload.get("error", {}).get("message") or payload.get("message") or detail)
    except (ValueError, TypeError):
        detail = exc.response.text[:500] or detail
    return HTTPException(status_code=429 if status == 429 else 502, detail=detail[:500])

@app.get("/", include_in_schema=False)
def index() -> HTMLResponse:
    html = (BASE_DIR / "static" / "index.html").read_text(encoding="utf-8")
    meta = f'<meta name="agent-token" content="{settings.api_token}">'
    return HTMLResponse(html.replace("</head>", meta + "\n</head>", 1), headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "agent-runtime", "version": "0.5.0", "database": "sqlite"}

@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready", "mode": "provider" if default_provider() else "unconfigured", "provider": default_provider(), "database": str(DB_PATH)}

@app.get("/api/providers")
def providers() -> dict:
    return {"providers": list_providers()}

@app.post("/api/providers/connect")
def provider_connect(request: ProviderConnectRequest) -> dict:
    try:
        return {"provider": connect_provider(request.provider_id, request.api_key, request.model, request.base_url)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.delete("/api/providers/{provider_id}")
def provider_disconnect(provider_id: str) -> dict[str, bool]:
    disconnect_provider(provider_id)
    return {"disconnected": True}

@app.post("/api/providers/define")
def provider_define(request: ProviderDefineRequest) -> dict:
    try:
        return {"provider": define_provider(request.provider_id, request.label, request.base_url, request.model, request.kind, request.api_key)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.delete("/api/providers/define/{provider_id}")
def provider_undefine(provider_id: str) -> dict[str, bool]:
    try:
        return {"removed": remove_provider(provider_id)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.get("/api/models")
def models(provider: str | None = None) -> dict:
    items = list_models(provider)
    active = sum(1 for item in items if item.get("enabled") and item.get("connected", True))
    return {"models": items, "active_count": active, "team_ready": active >= 2}


@app.post("/api/models")
def model_add(request: ModelRequest) -> dict:
    try:
        return {"model": add_model(request.provider_id, request.model_id, request.label, request.enabled)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/models/{model_ref:path}")
def model_update(model_ref: str, request: ModelUpdateRequest) -> dict:
    try:
        return {"model": update_model(model_ref, label=request.label, enabled=request.enabled)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/models/{model_ref:path}")
def model_delete(model_ref: str) -> dict[str, bool]:
    try:
        return {"removed": remove_model(model_ref)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.get("/api/scm")
def scm_connections() -> dict:
    return {"connections": scm_status()}

@app.post("/api/scm/connect")
def scm_connect(request: SCMConnectRequest) -> dict:
    try:
        return {"connection": connect_scm(request.provider, request.token)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.get("/api/skills")
def skills() -> dict:
    return {"skills": list_skills(), "learned": list_learned_skills()}

@app.get("/api/skills/search")
def skill_search(q: str = "") -> dict:
    return {"results": search_github(q.strip()) if q.strip() else []}

@app.get("/api/skills/research")
def skill_research(q: str = "", provider: str | None = None) -> dict:
    try:
        return research_skills(q, provider or default_provider())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (KeyError, httpx.HTTPError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

@app.get("/api/skill-authorizations")
def skill_authorization_list() -> dict: return {"requests": list_requests()}

@app.post("/api/skill-authorizations/{request_id}/approve")
def skill_authorization_approve(request_id: str) -> dict:
    try: return {"request": approve_request(request_id, install_skill)}
    except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, FileExistsError) as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc: raise HTTPException(status_code=502, detail=f"Installation impossible : {exc}") from exc

@app.post("/api/skill-authorizations/{request_id}/reject")
def skill_authorization_reject(request_id: str) -> dict:
    try: return {"request": reject_request(request_id)}
    except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/api/skills/import")
def skill_import(request: SkillImportRequest) -> dict:
    try:
        skill = import_skill(request.url, request.name) if request.kind == "web" else install_skill(request.url, request.kind, request.name)
        return {"skill": skill, "message": "Skill installe en etat desactive."}
    except (ValueError, FileExistsError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Installation impossible : {exc}") from exc

@app.patch("/api/skills/{skill_id}")
def skill_toggle(skill_id: str, request: SkillToggleRequest) -> dict:
    try:
        return {"skill": set_enabled(skill_id, request.enabled)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

@app.post("/api/learning/skill")
def learn_skill(request: LearningRequest) -> dict:
    try:
        return {"skill": learn_from_text(request.source_type, request.title, request.content, request.source_uri), "message": "Skill brouillon cree, desactive par securite."}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.get("/api/learning/skills")
def learned_skills() -> dict:
    return {"skills": list_learned_skills()}

@app.post("/api/learning/ai")
def learn_skill_with_model(request: LearningAIRequest) -> dict:
    provider_id = request.provider or default_provider()
    if not provider_id:
        raise HTTPException(status_code=503, detail="Aucun provider connecte. Connecte un provider dans l'onglet Providers.")
    content = request.content.strip()
    if not content and request.source_uri:
        try:
            content = fetch_url_text(request.source_uri)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Extraction de la source impossible : {exc}") from exc
    try:
        skill = learn_with_model(provider_id, request.source_type, request.title, content, request.source_uri)
        return {"skill": skill, "message": f"Skill brouillon gener? via {skill.get('generated_by')} et laisse desactive."}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (KeyError, httpx.HTTPError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    provider_id = request.provider or default_provider()
    if not provider_id:
        raise HTTPException(status_code=503, detail="Aucun provider connecte. Connecte un provider dans l'onglet Providers avant d'utiliser le chat.")
    try:
        user_message = request.message.strip()
        reply, model, usage, actions = chat_with_tools(provider_id, user_message, request.model, conversation_id=request.conversation_id)
        append_turn(request.conversation_id, user_message, reply)
        append_memory(request.conversation_id, user_message, reply)
        return ChatResponse(message=reply, conversation_id=request.conversation_id, mode="provider", model=model, usage=usage, actions=actions)
    except httpx.HTTPStatusError as exc:
        raise _provider_error(exc) from exc
    except (ValueError, KeyError, httpx.HTTPError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

class AgentTeamRequest(BaseModel):
    brief: str = Field(min_length=10, max_length=20000)
    models: list[dict[str, str]] | None = None


class TeamArtifactRequest(BaseModel):
    kind: str = Field(pattern="^(skill|agent)$")
    title: str = Field(min_length=2, max_length=120)


class AgentTeamControlRequest(BaseModel):
    action: str = Field(min_length=2, max_length=20)
    instruction: str = Field(default="", max_length=4000)


class FailoverRequest(BaseModel):
    enabled: bool


@app.get("/api/settings/failover")
def get_failover() -> dict:
    return {"enabled": settings.auto_model_failover}


@app.post("/api/settings/failover")
def set_failover(request: FailoverRequest) -> dict:
    settings.auto_model_failover = request.enabled
    return {"enabled": settings.auto_model_failover}


@app.get("/api/agent-memories")
def agent_memories(owner_type: str | None = None) -> dict:
    return {"memories": agent_memory.list_memories(owner_type)}

@app.get("/api/monitoring/summary")
def monitoring_summary() -> dict:
    return {"monitoring": observability.summary()}

@app.get("/api/monitoring/logs")
def monitoring_logs(limit: int = 100, level: str | None = None) -> dict:
    return {"logs": observability.recent(limit, level)}


@app.get("/api/agent-teams")
def agent_teams() -> dict:
    return {"sessions": list_agent_sessions()}


@app.post("/api/agent-teams")
def agent_team_create(request: AgentTeamRequest) -> dict:
    try:
        return {"session": create_agent_session(request.brief, request.models)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/agent-teams/{session_id}")
def agent_team_get(session_id: str) -> dict:
    try:
        return {"session": snapshot_agent_session(get_agent_session(session_id))}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/agent-teams/{session_id}/artifacts")
def agent_team_artifact(session_id: str, request: TeamArtifactRequest) -> dict:
    try:
        context = artifact_context(session_id)
        if request.kind == "skill":
            content = (
                "Contexte du besoin :\n" + context["brief"] + "\n\n"
                "Plan commun :\n" + context["plan"] + "\n\n"
                "Taches :\n" + json.dumps(context["tasks"], ensure_ascii=False, indent=2) + "\n\n"
                "Echanges de l'equipe :\n" + "\n".join(
                    f"{x.get('model') or x.get('agent')}: {x.get('content', '')}"
                    for x in context["transcript"][-18:]
                )
            )
            artifact = learn_from_text("team", request.title, content, f"team://{session_id}", generator="equipe-ia")
            return {"artifact": artifact, "message": "Skill brouillon cree par l'equipe et laisse desactive."}
        from pathlib import Path
        import re
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", request.title.lower()).strip("-")[:70] or "agent-equipe"
        target = Path(__file__).resolve().parent.parent / "agents" / slug
        if target.exists():
            raise HTTPException(status_code=409, detail="Cet agent brouillon existe deja.")
        target.mkdir(parents=True)
        payload = {"name": request.title, "status": "draft", "source_session": session_id, "brief": context["brief"], "plan": context["plan"], "tasks": context["tasks"], "models": context["models"]}
        (target / "AGENT.md").write_text("---\nname: " + request.title + "\nstatus: draft\nsource_session: " + session_id + "\n---\n\n# " + request.title + "\n\n## Mission\n" + context["brief"] + "\n\n## Plan produit par l'equipe\n" + (context["plan"] or "Aucun plan") + "\n\n## Taches\n" + json.dumps(context["tasks"], ensure_ascii=False, indent=2) + "\n\nCet agent est un brouillon desactive. Valider et tester avant activation.\n", encoding="utf-8")
        (target / "agent.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"artifact": {"name": request.title, "slug": slug, "status": "draft", "kind": "agent", "path": str(target), "source_session": session_id}, "message": "Agent brouillon cree par l'equipe et laisse desactive."}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/agent-teams/{session_id}/control")
def agent_team_control(session_id: str, request: AgentTeamControlRequest) -> dict:
    try:
        return {"session": control_agent_session(session_id, request.action, request.instruction)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/mcp")
def mcp_list() -> dict: return {"servers": list_servers()}

class MCPServerRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    transport: str = "stdio"
    command: str = ""
    args: list[str] = []
    url: str = ""

class MCPEnabledRequest(BaseModel):
    enabled: bool

@app.post("/api/mcp")
def mcp_add(request: MCPServerRequest) -> dict:
    try: return {"server": add_server(request.name, request.transport, request.command, request.args, request.url)}
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/api/mcp/{server_id}/connect")
def mcp_connect(server_id: str) -> dict:
    try: return {"server": connect_server(server_id)}
    except (ValueError, OSError, json.JSONDecodeError) as exc: raise HTTPException(status_code=502, detail=str(exc)) from exc

@app.post("/api/mcp/{server_id}/disconnect")
def mcp_disconnect(server_id: str) -> dict[str, bool]:
    disconnect_server(server_id); return {"disconnected": True}

@app.patch("/api/mcp/{server_id}")
def mcp_toggle(server_id: str, request: MCPEnabledRequest) -> dict:
    try: return {"server": set_mcp_enabled(server_id, request.enabled)}
    except ValueError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc

@app.delete("/api/mcp/{server_id}")
def mcp_delete(server_id: str) -> dict[str, bool]: return {"removed": remove_server(server_id)}


