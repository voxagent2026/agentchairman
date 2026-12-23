# Architecture du code ? Agent Chairman

Version de référence : runtime `0.5.0`

Cette documentation décrit le fonctionnement du runtime local Python/FastAPI, la circulation d'une requête, la gestion des providers et l'emplacement sûr de la clé Experiential.

## 1. Vue d'ensemble

```text
Navigateur local
      |
      | HTTP JSON
      v
FastAPI ? app/main.py
      |
      +--> Chat démo local
      +--> Providers ? app/providers.py
      |          |
      |          +--> Experiential gateway
      |          +--> OpenAI-compatible providers
      |          +--> Anthropic
      |
      +--> Skills ? app/skill_manager.py
      +--> Apprentissage ? app/learning.py
                    |
                    v
             SQLite ? app/database.py
```

Le principe est local-first : le navigateur parle uniquement au runtime local. La clé API n'est jamais envoyée au navigateur et n'est pas renvoyée par les routes de lecture.

## 2. Arborescence principale

```text
Agent Chairman/
|-- services/agent-runtime/
|   |-- app/
|   |   |-- main.py          # application FastAPI et routes HTTP
|   |   |-- providers.py     # adaptateurs LLM et connexions provider
|   |   |-- skill_manager.py # recherche, installation et activation des skills
|   |   |-- learning.py      # création de skills brouillons depuis une source
|   |   |-- database.py      # initialisation et connexions SQLite
|   |   |-- static/
|   |       |-- index.html   # structure de l'interface
|   |       |-- app.js       # interactions, chat et appels API
|   |       |-- styles.css   # design responsive
|   |-- tests/test_health.py # tests de santé, UTF-8 et provider
|   |-- data/agent_chairman.sqlite3
|   |-- skills/              # skills installés ou appris
|   |-- .env.example         # noms des variables, jamais les secrets
|-- docs/
```

## 3. Cycle d'une requête de chat

1. L'utilisateur saisit un message dans `app/static/index.html`.
2. `app/static/app.js` envoie `POST /api/chat`.
3. `app/main.py` valide le JSON avec `ChatRequest`.
4. En mode `demo`, une réponse locale est produite sans fournisseur externe.
5. En mode `provider`, `main.py` appelle `providers.chat(provider_id, message)`.
6. `providers.py` construit `POST {base_url}/chat/completions`.
7. La réponse et `usage` sont renvoyés au client.

## 4. Intégration Experiential / Grok

La configuration est déclarée dans `app/providers.py` :

```python
"experiential": {
    "label": "Experiential / Grok",
    "base_url": "https://api.experientiallabs.ai/v1",
    "kind": "openai",
    "fixed_model": "grok-4.7",
    "env_var": "EXPLABS_API_KEY",
}
```

Le code impose volontairement :

- base URL : `https://api.experientiallabs.ai/v1` ;
- modèle : `grok-4.7` ;
- protocole : OpenAI Chat Completions ;
- clé : variable d'environnement `EXPLABS_API_KEY` ;
- récupération de `usage` quand la gateway le fournit.

## 5. Où mettre la clé API

**Ne mets pas la clé dans `app/providers.py`, `app/main.py`, `app.js`, `index.html` ou un fichier versionné.**

### Test temporaire dans PowerShell

```powershell
$env:EXPLABS_API_KEY="ta_clé_experiential"

cd "C:\Users\HP\Documents\Agent Chairman\services\agent-runtime"
.\.venv\Scripts\python.exe -m app   # options : --host 127.0.0.1 --port 8778
```

Cette variable existe uniquement dans la fenêtre PowerShell courante.

### Configuration persistante pour l'utilisateur Windows

```powershell
[Environment]::SetEnvironmentVariable(
  "EXPLABS_API_KEY",
  "ta_clé_experiential",
  "User"
)
```

Ferme puis rouvre PowerShell après cette commande. Le fichier `.env.example` indique seulement le nom attendu :

```text
EXPLABS_API_KEY=
```

Si un fichier `.env` local est utilisé, il doit rester ignoré par Git et ne doit jamais être envoyé au navigateur.

### Vérifier sans afficher la clé

```powershell
if ($env:EXPLABS_API_KEY) {
    Write-Host "EXPLABS_API_KEY est définie"
} else {
    Write-Host "EXPLABS_API_KEY est absente"
}
```

## 6. Connexion dans l'application

Dans l'interface :

1. Ouvrir `Providers`.
2. Choisir `Experiential / Grok`.
3. Laisser le champ de clé vide pour utiliser `EXPLABS_API_KEY`.
4. Cliquer sur `Connecter`.
5. Choisir ensuite le mode provider pour effectuer un appel.

Le modèle n'est pas librement modifiable pour ce provider : il reste `grok-4.7`.

## 7. Routes API utiles

| Route | Fonction |
|---|---|
| `GET /health` | santé du runtime |
| `GET /ready` | disponibilité et base active |
| `POST /api/chat` | chat démo ou provider |
| `GET /api/providers` | liste sans clés |
| `POST /api/providers/connect` | connexion provider |
| `DELETE /api/providers/{id}` | déconnexion en mémoire |
| `GET /api/skills` | skills installés et appris |
| `POST /api/learning/skill` | créer un skill brouillon |

Exemple de requête provider :

```json
{
  "message": "Bonjour, présente-toi.",
  "conversation_id": "local-demo",
  "mode": "provider",
  "provider": "experiential"
}
```

La réponse contient notamment `model` et, si disponible, `usage` :

```json
{
  "mode": "provider",
  "model": "grok-4.7",
  "usage": {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0
  }
}
```

## 8. Sécurité

- Ne jamais mettre une clé réelle dans le code source.
- Ne jamais mettre une clé réelle dans `app.js` ou `index.html`.
- Ne jamais committer `.env`.
- Ne pas afficher la clé dans les logs.
- Ne pas envoyer la clé dans une requête navigateur.
- Utiliser une clé dédiée et révocable pour les tests.
- Révoquer une clé si elle a été publiée par erreur.

## 9. Tests et démarrage

```powershell
cd "C:\Users\HP\Documents\Agent Chairman\services\agent-runtime"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m app   # options : --host 127.0.0.1 --port 8778
```

Puis ouvrir <http://127.0.0.1:8778>.

Les tests couvrent la santé, la disponibilité, l'UTF-8 du pipeline d'apprentissage, la configuration Experiential et le refus propre lorsque `EXPLABS_API_KEY` est absente.

## 10. Extensions prévues

- stockage chiffré des secrets ;
- PostgreSQL + pgvector pour la mémoire sémantique ;
- Redis pour cache et tâches temporaires ;
- streaming et tool-calls conservés dans l'adaptateur OpenAI-compatible ;
- validation humaine avant activation d'un skill appris.
