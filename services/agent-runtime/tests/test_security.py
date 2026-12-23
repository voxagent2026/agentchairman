from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
TOKEN = {"X-Agent-Token": "test-token"}


def test_api_requires_token() -> None:
    assert client.get("/api/mcp").status_code == 401
    assert client.get("/api/mcp", headers={"X-Agent-Token": "mauvais"}).status_code == 401
    assert client.get("/api/mcp", headers=TOKEN).status_code == 200


def test_foreign_origin_cannot_register_mcp_command() -> None:
    body = {"name": "x", "transport": "stdio", "command": "calc.exe"}
    r = client.post("/api/mcp", json=body, headers={**TOKEN, "Origin": "https://evil.example"})
    assert r.status_code == 403
    r = client.options("/api/mcp", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert r.status_code == 403
    assert "access-control-allow-origin" not in r.headers


def test_same_origin_is_accepted() -> None:
    r = client.get("/api/mcp", headers={**TOKEN, "Origin": "http://testserver"})
    assert r.status_code == 200


def test_unknown_host_rejected() -> None:
    assert client.get("/health", headers={"Host": "evil.example"}).status_code == 400


def test_index_injects_token_and_public_routes_stay_open() -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert 'name="agent-token" content="test-token"' in r.text
    assert r.headers["cache-control"] == "no-store"
    assert client.get("/health").status_code == 200


def test_settings_port_and_host(monkeypatch) -> None:
    from app import settings as s

    monkeypatch.setenv("AGENT_HOST", "192.168.1.20")
    monkeypatch.setenv("AGENT_PORT", "9000")
    conf = s.load_settings()
    assert (conf.host, conf.port, conf.url) == ("192.168.1.20", 9000, "http://192.168.1.20:9000")
    assert "192.168.1.20" in conf.allowed_hosts
    monkeypatch.delenv("AGENT_HOST")
    monkeypatch.delenv("AGENT_PORT")
    assert s.load_settings().url == "http://127.0.0.1:8778"
    monkeypatch.setenv("AGENT_PORT", "99999")
    try:
        s.load_settings()
    except ValueError:
        pass
    else:
        raise AssertionError("port invalide accepté")
