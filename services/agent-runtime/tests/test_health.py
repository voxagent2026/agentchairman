from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_ready() -> None:
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"

def test_learning_pipeline_keeps_utf8(tmp_path, monkeypatch) -> None:
    from app import learning
    monkeypatch.setattr(learning, "SKILLS_DIR", tmp_path / "skills")
    title = "\u0043r\u00e9er un rapport PDF"
    content = "\u00c9tape : v\u00e9rifier la m\u00e9moire et la s\u00e9curit\u00e9."
    result = learning.learn_from_text("documentation", title, content)
    assert result["slug"].startswith("creer-un-rapport-pdf")
    assert result["name"] == title
    saved = (tmp_path / "skills" / result["slug"] / "SKILL.md").read_text(encoding="utf-8")
    assert "\u00e9moire" in saved


def test_experiential_uses_env_key_and_fixed_model(monkeypatch) -> None:
    from app import providers
    monkeypatch.setenv("EXPLABS_API_KEY", "test-secret")
    result = providers.connect_provider("experiential")
    assert result["model"] == "grok-4.7"
    assert result["id"] == "experiential"
    assert providers.PROVIDERS["experiential"]["base_url"] == "https://api.experientiallabs.ai/v1"


def test_experiential_requires_environment_key(monkeypatch) -> None:
    from app import providers
    monkeypatch.delenv("EXPLABS_API_KEY", raising=False)
    try:
        providers.connect_provider("experiential")
    except ValueError as exc:
        assert "EXPLABS_API_KEY" in str(exc)
    else:
        raise AssertionError("Missing Experiential key should fail")


def test_claude_opus_experiential_uses_supported_temperature(monkeypatch) -> None:
    from app import providers

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": 1}}

    class FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers, json):
            captured["json"] = json
            return FakeResponse()

    monkeypatch.setattr(providers.httpx, "Client", lambda timeout: FakeClient())
    providers._openai_chat(
        {"base_url": "https://api.experientiallabs.ai/v1", "api_key": "x", "model": "claude-opus-5.5"},
        "hi",
        "claude-opus-5.5",
    )
    assert captured["json"]["model"] == "claude-opus-5.5"
    assert captured["json"]["temperature"] == 1.0


def test_provider_quota_error_is_429(monkeypatch) -> None:
    import httpx
    from app import main

    request = httpx.Request("POST", "https://provider.test/v1/chat/completions")
    response = httpx.Response(429, request=request, json={"error": {"message": "insufficient_quota"}})
    monkeypatch.setattr(main, "chat_with_tools", lambda *args, **kwargs: (_ for _ in ()).throw(httpx.HTTPStatusError("quota", request=request, response=response)))
    result = client.post("/api/chat", headers={"X-Agent-Token": "test-token"}, json={"message": "test", "provider": "experiential-claude-opus-5-5"})
    assert result.status_code == 429
    assert result.json()["detail"] == "insufficient_quota"


def test_models_endpoint_reports_team_readiness(monkeypatch):
    from app import main
    monkeypatch.setattr(main, "list_models", lambda provider=None: [
        {"ref":"a", "enabled":True, "connected":True},
        {"ref":"b", "enabled":False, "connected":True},
    ])
    result = main.models()
    assert result["active_count"] == 1
    assert result["team_ready"] is False
