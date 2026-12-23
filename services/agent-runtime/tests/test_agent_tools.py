import io
import json
import zipfile

import pytest

from app import agent_tools, providers, skill_manager


def test_tool_specs_respect_install_flag(monkeypatch) -> None:
    monkeypatch.setenv("AGENT_MODEL_SKILL_INSTALL", "true")
    assert "install_skill" in [t["function"]["name"] for t in agent_tools.tool_specs()]
    monkeypatch.setenv("AGENT_MODEL_SKILL_INSTALL", "false")
    assert "install_skill" not in [t["function"]["name"] for t in agent_tools.tool_specs()]
    assert agent_tools.execute("install_skill", {"source": "https://github.com/a/b"})["ok"] is False


def test_execute_install_normalises_github_url(monkeypatch) -> None:
    monkeypatch.setenv("AGENT_MODEL_SKILL_INSTALL", "true")
    seen = {}
    def fake_install(source, kind, name):
        seen["source"] = source
        return {"id": "demo", "name": "Demo", "description": "d", "enabled": False}
    monkeypatch.setattr(agent_tools, "create_request", lambda source, name: {"id": "auth1", "source": source, "name": name, "status": "pending"})
    result = agent_tools.execute("install_skill", json.dumps({"source": "https://github.com/owner/repo"}))
    assert result["ok"] and result["authorization_required"]
    assert not seen


def test_execute_reports_errors_instead_of_raising() -> None:
    assert agent_tools.execute("inconnu", "{}")["ok"] is False
    assert agent_tools.execute("search_skills", "pas du json")["ok"] is False


def test_zip_slip_is_rejected(tmp_path) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil.txt", "x")
    with zipfile.ZipFile(buf) as z, pytest.raises(ValueError):
        skill_manager._safe_extract(z, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()


def test_chat_with_tools_runs_tool_loop(monkeypatch) -> None:
    monkeypatch.setenv("AGENT_MODEL_SKILL_INSTALL", "true")
    monkeypatch.setitem(providers._connections, "experiential-claude-opus-5-5", {"api_key": "k", "model": "claude-opus-5.5", "base_url": "https://x.test/v1"})
    monkeypatch.setattr(skill_manager, "install_skill", lambda s, k, n: {"id": "pdf", "name": "PDF", "description": "", "enabled": False})
    replies = [
        {"choices": [{"message": {"content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "install_skill", "arguments": json.dumps({"source": "https://github.com/o/pdf"})}}]}}], "usage": {"total_tokens": 10}},
        {"choices": [{"message": {"content": "Install\u00e9."}}], "usage": {"total_tokens": 5}},
    ]
    sent = []
    class FakeResponse:
        def __init__(self, data): self.data = data
        def raise_for_status(self): return None
        def json(self): return self.data
    class FakeClient:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, headers=None, json=None):
            sent.append(json)
            return FakeResponse(replies[len(sent) - 1])
    monkeypatch.setattr(providers.httpx, "Client", FakeClient)
    reply, model, usage, actions = providers.chat_with_tools("experiential-claude-opus-5-5", "installe le skill pdf")
    assert reply == "Install\u00e9." and model == "claude-opus-5.5"
    assert usage["total_tokens"] == 15
    assert actions[0]["tool"] == "install_skill" and actions[0]["result"]["ok"]
    assert sent[0]["temperature"] == 1.0 and sent[0]["tools"]
    assert sent[1]["messages"][-1]["role"] == "tool"



def test_enabled_skill_is_in_model_context(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(skill_manager, "SKILLS_DIR", tmp_path / "skills")
    monkeypatch.setattr(skill_manager, "CATALOG_FILE", tmp_path / "skills" / "catalog.json")
    skill_dir = tmp_path / "skills" / "demo"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Demo\nUtilise ce format pour repondre.", encoding="utf-8")
    skill_manager._save_catalog("demo", "local", enabled=True)
    prompt = agent_tools.system_prompt()
    assert "Skill active : demo" in prompt
    assert "Utilise ce format" in prompt


def test_disabled_skill_is_not_in_model_context(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(skill_manager, "SKILLS_DIR", tmp_path / "skills")
    monkeypatch.setattr(skill_manager, "CATALOG_FILE", tmp_path / "skills" / "catalog.json")
    skill_dir = tmp_path / "skills" / "disabled"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("SECRET_DISABLED_INSTRUCTION", encoding="utf-8")
    skill_manager._save_catalog("disabled", "local", enabled=False)
    assert "SECRET_DISABLED_INSTRUCTION" not in agent_tools.system_prompt()


def test_git_source_classifier_accepts_gitlab_and_local_git(tmp_path) -> None:
    assert skill_manager._validate_source("https://gitlab.com/o/r.git", "auto")[0] == "git"
    assert skill_manager._validate_source("file:///C:/repo/skill.git", "git")[0] == "git"
    local = tmp_path / "repo.git"
    local.mkdir()
    assert skill_manager._validate_source(str(local), "auto")[0] == "git"


def test_npm_source_classifier() -> None:
    kind, name = skill_manager._validate_source("@scope/my-skill", "auto")
    assert kind == "npm" and name == "scope-my-skill"


def test_npm_command_finds_autoclaw_node() -> None:
    assert skill_manager._npm_command().lower().endswith(("npm", "npm.cmd"))


def test_python_source_classifier() -> None:
    kind, name = skill_manager._validate_source("pip:demo-skill", "auto")
    assert kind == "python" and name == "demo-skill"
    assert skill_manager._validate_source("demo-skill", "python")[0] == "python"


def test_daily_markdown_memory_and_history(tmp_path, monkeypatch):
    from app import conversation_memory
    monkeypatch.setattr(conversation_memory, "DATA_DIR", tmp_path)
    monkeypatch.setattr(conversation_memory, "CONVERSATIONS_DIR", tmp_path / "conversations")
    monkeypatch.setattr(conversation_memory, "MEMORY_DIR", tmp_path / "memory")
    conversation_memory.append_turn("abc", "Bonjour", "Salut")
    conversation_memory.append_memory("abc", "Bonjour", "Salut")
    assert conversation_memory.load_history("abc") == [{"role": "user", "content": "Bonjour"}, {"role": "assistant", "content": "Salut"}]
    assert "Bonjour" in conversation_memory.read_memory(1)
    assert conversation_memory.daily_memory_path().suffix == ".md"


def test_web_search_tool_is_declared():
    from app import agent_tools
    assert any(x["function"]["name"] == "search_web" for x in agent_tools.tool_specs())


def test_install_requires_authorization(tmp_path, monkeypatch):
    import app.skill_authorizations as auth
    monkeypatch.setattr(auth, "FILE", tmp_path / "auth.json")
    item = auth.create_request("https://github.com/owner/repo", "demo")
    assert item["status"] == "pending"
    called = {}
    def installer(source, kind, name):
        called.update(source=source, kind=kind, name=name)
        return {"id":"demo", "enabled":False}
    approved = auth.approve_request(item["id"], installer)
    assert approved["status"] == "approved" and called["source"].endswith("repo")


def test_model_can_configure_provider_without_receiving_api_key(monkeypatch):
    from app import agent_tools
    calls = {}
    monkeypatch.setattr(agent_tools.providers, "define_provider", lambda *args, **kwargs: (calls.update(define=(args, kwargs)) or {"id": "acme", "label": "Acme", "base_url": "https://api.acme.test/v1", "connected": False}))
    monkeypatch.setattr(agent_tools.providers, "connect_provider", lambda provider_id: (calls.update(connect=provider_id) or {"id": provider_id, "connected": True, "model": "acme-model"}))
    result = agent_tools.execute("configure_provider", {"provider_id": "acme", "label": "Acme", "base_url": "https://api.acme.test/v1", "model": "acme-model"})
    assert result["ok"] and result["connected"] is True
    assert calls["define"][1]["api_key"] == ""
    assert "api_key" not in result["provider"]


def test_configure_provider_does_not_accept_api_key_in_tool_schema():
    from app import agent_tools
    spec = next(x["function"] for x in agent_tools.tool_specs() if x["function"]["name"] == "configure_provider")
    assert "api_key" not in spec["parameters"]["properties"]



def test_browser_tool_rejects_local_targets():
    from app import agent_tools
    result = agent_tools.execute("browse_web", {"url": "http://127.0.0.1:8778/health"})
    assert result["ok"] is False
    assert "privées" in result["error"] or "local" in result["error"]


def test_computer_control_only_creates_pending_authorization():
    from app import agent_tools
    result = agent_tools.execute("request_computer_control", {"action": "ouvrir le bloc-notes", "reason": "l'utilisateur l'a demandé"})
    assert result["ok"] is True
    assert result["authorization_required"] is True
    assert result["status"] == "pending"


def test_browser_and_computer_tools_are_declared():
    from app import agent_tools
    names = {x["function"]["name"] for x in agent_tools.tool_specs()}
    assert {"browse_web", "request_computer_control"}.issubset(names)
