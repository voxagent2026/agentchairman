# Agent Chairman

Agent IA BYOK (Bring Your Own Key), local et cloud, conçu pour évoluer vers une application mobile.

## Architecture initiale

- `services/agent-runtime/` : runtime de l'agent (Python/FastAPI)
- `docs/architecture.md` : décisions d'architecture

## Démarrage du runtime

```powershell
cd services/agent-runtime
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m app   # défaut http://127.0.0.1:8778 ; options --host / --port ou AGENT_HOST / AGENT_PORT dans .env
```

Vérification : http://127.0.0.1:8778/health

## Principes

1. Les clés API restent côté serveur et sont chiffrées.
2. Le runtime agent reste indépendant de Node.js et Spring Boot.
3. Les skills sont versionnés, testés et soumis à permissions.
4. L'application mobile communiquera exclusivement avec l'API.
5. Aucun outil externe ou provider n'est activé par défaut.
