from app import agent_memory, orchestration


def test_team_requires_three_models(monkeypatch):
    monkeypatch.setattr(orchestration.providers, "list_providers",
                        lambda: [{"id": "p1", "connected": True, "label": "P1"}])
    monkeypatch.setattr(orchestration.providers, "list_models",
                        lambda _pid: [{"model_id": "m1", "enabled": True}])
    try:
        orchestration.create_session("Creer un agent developpeur pour une application")
    except ValueError as exc:
        assert "modeles" in str(exc).lower()
    else:
        raise AssertionError("trois modeles requis")


def test_team_uses_first_three_models(monkeypatch):
    providers_list = [
        {"id": "p1", "connected": True, "label": "Alpha"},
        {"id": "p2", "connected": True, "label": "Beta"},
    ]
    models = {
        "p1": [{"model_id": "m1", "enabled": True}, {"model_id": "m2", "enabled": True}],
        "p2": [{"model_id": "m3", "enabled": True}],
    }
    monkeypatch.setattr(orchestration.providers, "list_providers", lambda: providers_list)
    monkeypatch.setattr(orchestration.providers, "list_models", lambda pid: models.get(pid, []))
    picked = orchestration._choose_models()
    assert [m["name"] for m in picked] == ["Modele 1", "Modele 2", "Modele 3"]
    assert [m["model"] for m in picked] == ["m1", "m2", "m3"]
    assert "role" not in picked[0]


def test_team_controls_and_snapshot(monkeypatch):
    monkeypatch.setattr(orchestration.providers, "list_providers",
                        lambda: [{"id": "p1", "connected": True, "label": "P1"}])
    monkeypatch.setattr(orchestration.providers, "list_models",
                        lambda _pid: [{"model_id": "m1", "enabled": True},
                                      {"model_id": "m2", "enabled": True},
                                      {"model_id": "m3", "enabled": True}])
    monkeypatch.setattr(orchestration, "_run", lambda session: None)
    item = orchestration.create_session("Creer une equipe pour un projet de gestion")
    sid = item["id"]
    assert orchestration.control(sid, "pause")["status"] == "paused"
    instructed = orchestration.control(sid, "instruct", "Priorise la securite et le budget")
    assert instructed["transcript"][-1]["kind"] == "instruction"
    assert orchestration.control(sid, "resume")["status"] == "running"
    assert orchestration.control(sid, "stop")["status"] == "stopping"


def test_parse_tasks_normalises_owner():
    raw = ('{"taches":[{"titre":"API","responsable":"Modele 2","description":"d"},'
           '{"titre":"UI","responsable":"inconnu"}]}')
    tasks = orchestration._parse_tasks(raw, ["Modele 1", "Modele 2", "Modele 3"])
    assert tasks[0]["responsable"] == "Modele 2"
    assert tasks[1]["responsable"] == "Modele 1"


def test_agent_and_shared_memory_persist():
    agent_memory.append("agent", "p1::m1", "Decision privee")
    agent_memory.append("team", "team-test", "Decision commune")
    assert "Decision privee" in agent_memory.read("agent", "p1::m1")
    assert "Decision commune" in agent_memory.read("team", "team-test")



def test_automatic_model_failover(monkeypatch):
    monkeypatch.setattr(orchestration.providers, "list_providers", lambda: [
        {"id": "p1", "connected": True, "label": "P1"},
        {"id": "p2", "connected": True, "label": "P2"},
        {"id": "p3", "connected": True, "label": "P3"},
    ])
    monkeypatch.setattr(orchestration.providers, "list_models", lambda pid: [{"model_id": pid + "-m", "enabled": True}])
    monkeypatch.setattr(orchestration.settings, "auto_model_failover", True)
    calls = []
    def chat(provider, prompt, model=None):
        calls.append(provider)
        if provider == "p1":
            raise RuntimeError("429 Too Many Requests")
        return "reponse de secours", model, {}
    monkeypatch.setattr(orchestration.providers, "chat", chat)
    session = orchestration.Session("failover-test", "Tester le basculement automatique", orchestration._choose_models())
    result = orchestration._call(session, session.models[0], "Reponds")
    assert result == "reponse de secours"
    assert calls[0] == "p1"
    assert calls[1] == "p2"
    assert session.failover_count == 1
    assert session.models[0]["provider"] == "p2"


def test_team_accepts_two_models(monkeypatch):
    monkeypatch.setattr(orchestration.providers, "list_providers", lambda: [
        {"id": "p1", "connected": True, "label": "P1"},
        {"id": "p2", "connected": True, "label": "P2"},
    ])
    monkeypatch.setattr(orchestration.providers, "list_models", lambda pid: [{"model_id": pid + "-m", "enabled": True}])
    picked = orchestration._choose_models()
    assert len(picked) == 2
