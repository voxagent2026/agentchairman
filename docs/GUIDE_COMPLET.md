# GUIDE COMPLET — Agent Chairman

> Guide généré automatiquement le 2026-11-04 19:32 (Atlantic/Reykjavik) depuis l'état réel du dépôt.
> Dernière modification du code observée : **2026-09-23 13:47:50** ; dernière note de cadrage : **2026-09-27 18:47:05**.
> Fichiers inspectés : **100** (hors `.venv`, `data`, caches, journaux et temporaires).

## 1. Présentation

Agent Chairman est un runtime local Python/FastAPI avec interface web statique. Il fournit un chat avec appels d'outils, des providers LLM interchangeables, une gestion de modèles, des skills installables et apprenables, des serveurs MCP, une mémoire persistante et une orchestration multi-agents où deux à trois modèles discutent, établissent un plan commun puis se répartissent les tâches.

Le service écoute par défaut sur `127.0.0.1:8778`. Le principe reste local-first : les clés API vivent côté serveur, ne sont jamais renvoyées au navigateur et ne sont pas journalisées.

Versions constatées : l'API annonce `0.5.0` (`/health`, métadonnées FastAPI) tandis que `pyproject.toml` déclare encore `0.1.0` pour le package `agent-chairman-runtime`. Cette divergence est documentaire ; elle n'empêche pas le fonctionnement.

## 2. Architecture et arborescence

```text
Agent Chairman/
|-- services/agent-runtime/
|   |-- app/
|   |   |-- main.py                  # application FastAPI, modèles Pydantic et routes HTTP
|   |   |-- providers.py             # providers OpenAI-compatible / Anthropic, modèles, connexions, tool-calls
|   |   |-- orchestration.py         # équipes de 2 à 3 modèles, plan commun, tâches, pause/reprise
|   |   |-- database.py              # SQLite et schéma complet
|   |   |-- conversation_memory.py   # historique JSONL et mémoire Markdown quotidienne
|   |   |-- agent_memory.py          # mémoires privées (par modèle) et partagées (par équipe)
|   |   |-- learning.py              # ingestion de sources et génération de skills brouillons
|   |   |-- skill_manager.py         # recherche, import, installation et activation contrôlée
|   |   |-- skill_authorizations.py  # demandes d'autorisation d'installation
|   |   |-- agent_tools.py           # outils appelables par le modèle (web, skills, équipes, mémoire)
|   |   |-- mcp_manager.py           # serveurs MCP stdio persistés
|   |   |-- observability.py         # journaux runtime et résumé de monitoring
|   |   |-- security.py              # protection des requêtes locales (hôte, origine, jeton)
|   |   |-- settings.py              # hôte, port, jeton, origines, hosts, basculement
|   |   |-- static/                  # index.html, app.js, styles.css
|   |-- tests/                       # 5 fichiers pytest
|   |-- skills/                      # skills installés et catalogue
|   |-- agents/                      # agents brouillons produits par les équipes
|   |-- data/                        # état runtime (SQLite, JSON, conversations, mémoire)
|   |-- .env.example                 # noms de variables, sans secrets
|   |-- start.ps1 / start.bat
|   |-- pyproject.toml
|-- docs/                            # documentation et guides
|-- README.md
```

L'interface expose neuf vues : Assistant, Apprentissage, Équipe IA, Skills, Mémoire, Providers, MCP, Connexions et Système.

## 3. Installation et démarrage

Dans PowerShell :

```powershell
cd "C:\Users\HP\Documents\Agent Chairman\services\agent-runtime"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m app --host 127.0.0.1 --port 8778
```

Les scripts `start.ps1` et `start.bat` assurent le même démarrage. `start.ps1` accepte `-Port` et `-HostAddress`. Ouvrir ensuite `http://127.0.0.1:8778`.

Variables principales :

| Variable | Rôle | Défaut |
|---|---|---|
| `AGENT_HOST` | adresse d'écoute | `127.0.0.1` |
| `AGENT_PORT` | port d'écoute | `8778` |
| `AGENT_API_TOKEN` | jeton exigé sur `/api/*` | généré aléatoirement au démarrage |
| `AGENT_ALLOWED_HOSTS` | hosts supplémentaires acceptés | aucun |
| `AGENT_ALLOWED_ORIGINS` | origines CORS autorisées | aucune |
| `AGENT_AUTO_MODEL_FAILOVER` | bascule automatique entre modèles d'équipe | `true` |
| `AGENT_MODEL_SKILL_INSTALL` | autorise un modèle à demander une installation de skill | `true` |
| `DEFAULT_PROVIDER` | provider utilisé par défaut | premier connecté |

Les clés providers sont lues depuis l'environnement ou le `.env` local. Ne jamais placer une clé réelle dans le dépôt, l'interface, les journaux ou cette documentation.

## 4. Routes API

Toutes les routes `/api/*` exigent l'en-tête `X-Agent-Token`. Les payloads sont validés par des modèles Pydantic dans `app/main.py`.

| Méthode | Route | Fonction |
|---|---|---|
| `GET` | `/` | Interface HTML avec injection du jeton local |
| `GET` | `/health` | Santé, version, type de base |
| `GET` | `/ready` | Disponibilité, provider par défaut, chemin SQLite |
| `GET` | `/api/providers` | Liste des providers, sans clés |
| `POST` | `/api/providers/connect` | Connexion d'un provider |
| `DELETE` | `/api/providers/{provider_id}` | Déconnexion en mémoire |
| `POST` | `/api/providers/define` | Création d'un provider personnalisé |
| `DELETE` | `/api/providers/define/{provider_id}` | Suppression d'un provider personnalisé |
| `GET` | `/api/models` | Modèles, `active_count`, `team_ready` |
| `POST` | `/api/models` | Ajout d'un modèle |
| `PATCH` | `/api/models/{model_ref:path}` | Libellé ou activation d'un modèle |
| `DELETE` | `/api/models/{model_ref:path}` | Suppression d'un modèle non intégré |
| `GET` | `/api/scm` | État GitHub / GitLab |
| `POST` | `/api/scm/connect` | Connexion SCM par token |
| `GET` | `/api/skills` | Skills installés et skills appris |
| `GET` | `/api/skills/search?q=` | Recherche GitHub de `SKILL.md` |
| `GET` | `/api/skills/research?q=` | Recherche web + GitHub, synthèse éventuelle |
| `GET` | `/api/skill-authorizations` | Demandes d'installation |
| `POST` | `/api/skill-authorizations/{request_id}/approve` | Approbation et installation |
| `POST` | `/api/skill-authorizations/{request_id}/reject` | Rejet d'une demande |
| `POST` | `/api/skills/import` | Import ou installation d'un skill |
| `PATCH` | `/api/skills/{skill_id}` | Activation ou désactivation |
| `POST` | `/api/learning/skill` | Skill brouillon depuis un texte |
| `GET` | `/api/learning/skills` | Skills appris |
| `POST` | `/api/learning/ai` | Skill brouillon rédigé par un modèle |
| `POST` | `/api/chat` | Chat avec outils et historique |
| `GET` | `/api/settings/failover` | État du basculement automatique |
| `POST` | `/api/settings/failover` | Activation du basculement |
| `GET` | `/api/agent-memories` | Mémoires privées et partagées |
| `GET` | `/api/monitoring/summary` | Compteurs de journaux |
| `GET` | `/api/monitoring/logs` | Journaux récents, filtre `level` |
| `GET` | `/api/agent-teams` | Sessions d'équipe |
| `POST` | `/api/agent-teams` | Création d'une équipe |
| `GET` | `/api/agent-teams/{session_id}` | Snapshot d'une session |
| `POST` | `/api/agent-teams/{session_id}/artifacts` | Skill ou agent brouillon |
| `POST` | `/api/agent-teams/{session_id}/control` | `pause`, `resume`, `stop`, `instruct` |
| `GET` | `/api/mcp` | Serveurs MCP |
| `POST` | `/api/mcp` | Ajout d'un serveur |
| `POST` | `/api/mcp/{server_id}/connect` | Connexion stdio et `tools/list` |
| `POST` | `/api/mcp/{server_id}/disconnect` | Déconnexion |
| `PATCH` | `/api/mcp/{server_id}` | Activation d'un serveur |
| `DELETE` | `/api/mcp/{server_id}` | Suppression |

Le chat exige un provider connecté : sans provider, `POST /api/chat` renvoie `503`. Il n'existe plus de mode démo. La réponse contient `message`, `conversation_id`, `mode`, `model`, `usage` éventuel et `actions` (outils exécutés).

## 5. Providers et modèles

Providers intégrés dans `app/providers.py` : `openrouter`, `orcarouter`, `openai`, `anthropic`, `gemini`, `xai`, `bedrock`, `custom`, ainsi que six entrées Experiential : `experiential` (`grok-4.7`), `experiential-nemotron` (`nemotron-3-ultra-550b-a55b`), `experiential-luna` (`gpt-5.6-luna`), `experiential-claude-opus-5-5` (`claude-opus-5.5`), `experiential-gpt-6-luna` (`gpt-6-luna`) et `experiential-gpt-6-sol` (`gpt-6-sol`).

- Les providers OpenAI-compatible utilisent `{base_url}/chat/completions` avec un header Bearer.
- Anthropic utilise `/v1/messages` et ses en-têtes dédiés.
- Les modèles Experiential sont fixes et imposés par le code ; la clé attendue est `EXPLABS_API_KEY`. Pour `claude-opus-5.5`, la température est forcée à `1.0`.
- Bedrock est déclaré mais nécessite une configuration AWS IAM/région non implémentée.
- Les providers personnalisés sont persistés dans `data/providers.json`, les modèles dans `data/models.json`.
- Un modèle intégré ne peut pas être supprimé ; il peut être désactivé.
- `GET /api/models` calcule `active_count` et `team_ready` (`active_count >= 2`), utilisés par l'écran Équipe IA.
- Le basculement automatique entre modèles est actif par défaut et réglable via `AGENT_AUTO_MODEL_FAILOVER` ou l'API `settings/failover`.

## 6. Orchestration multi-agents

`app/orchestration.py` implémente une équipe de **2 à 3 modèles** (`TEAM_SIZE = 3`, `MIN_TEAM_MODELS = 2`) :

1. chaque modèle se présente et pose des questions ;
2. trois tours de discussion (`CHAT_ROUNDS = 3`) permettent de réagir aux autres ;
3. chaque modèle propose un plan, le dernier consolide un plan commun ;
4. le plan est converti en tâches JSON avec responsable, dépendances et critère de validation.

Une session peut être mise en pause, reprise, arrêtée ou recevoir une instruction utilisateur. Les snapshots contiennent le transcript, le plan, les tâches, l'erreur éventuelle, `failover_count` et les mémoires.

Chaque modèle dispose d'une mémoire privée (clé `provider::model`) et l'équipe d'une mémoire partagée (clé de session), stockées dans la table `agent_memories` (24 000 caractères maximum par mémoire). Les sessions sont persistées dans `team_sessions` et rechargées au démarrage.

Si `auto_model_failover` est actif et qu'un modèle échoue, l'orchestrateur tente un autre modèle disponible, met à jour le siège de l'équipe et journalise l'événement. Ce basculement concerne l'orchestration, pas le chat simple.

Depuis une session terminée, `POST /api/agent-teams/{id}/artifacts` produit :

- `kind = "skill"` : un skill brouillon désactivé, généré depuis le brief, le plan, les tâches et les échanges ;
- `kind = "agent"` : un dossier `agents/<slug>/` contenant `AGENT.md` et `agent.json`, marqué `draft` et désactivé.

## 7. Skills, apprentissage et MCP

Skills installés (répertoires contenant `SKILL.md`) : `browser-use`, `cr-er-un-rapport-pdf`, `organiser-ses-notes-hebdo`, `skill-researcher-web-github`, `total-recall`, `tsserver`.

Seul `browser-use` est activé dans `skills/catalog.json`. Les skills absents du catalogue sont désactivés par défaut. Un skill importé ou appris reste désactivé jusqu'à une activation explicite via `PATCH /api/skills/{skill_id}`.

Le gestionnaire accepte les sources Git/GitHub/GitLab, skills.sh, les packages Python/PyPI et npm. Les archives sont extraites avec protection contre le zip-slip ; les liens symboliques sont refusés. Les commandes git/npm sont lancées en mode non interactif. L'installation par un modèle ne déclenche pas de téléchargement : elle crée une demande dans `data/skill_authorizations.json`, approuvée ou rejetée par l'utilisateur.

L'apprentissage enregistre la source dans `learning_sources`, écrit un `SKILL.md` brouillon et une ligne dans `learned_skills`. `POST /api/learning/ai` peut faire rédiger le skill par un provider connecté ; le résultat reste désactivé. Les recherches web/GitHub n'installent ni n'exécutent le contenu trouvé.

MCP est persisté dans `data/mcp_servers.json`. Le transport `stdio` est opérationnel (initialize, tools/list). Le transport SSE est accepté à la déclaration mais la connexion renvoie une erreur explicite : non disponible.

## 8. Base de données et persistance

SQLite est initialisé par `app/database.py` dans `services/agent-runtime/data/agent_chairman.sqlite3`. Tables : `learning_sources`, `learned_skills`, `agent_memories`, `runtime_logs`, `team_sessions`.

Autres données locales :

- `data/providers.json` et `data/models.json` : providers personnalisés et modèles ;
- `data/mcp_servers.json` : serveurs MCP ;
- `data/skill_authorizations.json` : demandes d'installation ;
- `data/conversations/*.jsonl` : historique des conversations (40 derniers messages chargés) ;
- `data/memory/YYYY-MM-DD.md` : mémoire Markdown quotidienne (12 000 caractères lus au maximum).

Ce répertoire contient de l'état local et ne doit pas être remplacé, versionné ou inclus dans une régénération documentaire.

## 9. Tests

Cinq fichiers, 40 tests : `tests/test_health.py` (8), `tests/test_security.py` (6), `tests/test_agent_tools.py` (19), `tests/test_agent_teams.py` (7).

```powershell
cd "C:\Users\HP\Documents\Agent Chairman\services\agent-runtime"
.\.venv\Scripts\python.exe -m pytest -q
```

Couverture principale : santé/readiness, UTF-8 du pipeline d'apprentissage, providers Experiential et température, erreur de quota 429, préparation d'équipe, sécurité locale (jeton, origine, host), outils agent (recherche web, navigateur, installation avec autorisation, configuration de provider sans clé), protection zip-slip, mémoire privée/partagée, basculement automatique et contrôle des sessions.

## 10. Sécurité

- Écoute locale par défaut (`127.0.0.1`).
- Jeton `X-Agent-Token` obligatoire sur `/api/*`, injecté dans la page servie par le runtime.
- Anti DNS-rebinding : seuls les hosts autorisés sont acceptés.
- CORS fermé par défaut ; origines explicites via `AGENT_ALLOWED_ORIGINS`.
- Comparaison du jeton en temps constant (`hmac.compare_digest`).
- Les clés restent en mémoire du runtime et ne sont jamais renvoyées par les routes de lecture.
- Les journaux passent par `observability.sanitize`, qui masque les motifs de type clé, token, secret ou mot de passe.
- L'outil navigateur refuse les adresses privées, locales et réservées (anti-SSRF basique) et ne lit que HTML/texte.
- Les installations de skills sont désactivées par défaut et soumises à autorisation ; aucun skill n'est activé automatiquement.
- Ne pas modifier `.env`, les clés, la base ou les skills installés pendant une mise à jour de documentation.

## 11. Dépannage

**Le service ne démarre pas** : vérifier l'environnement virtuel, exécuter `python -m pip install -e ".[dev]"`, puis `python -m app` depuis `services/agent-runtime`.

**Aucun provider disponible** : vérifier sans afficher la valeur que la variable de clé correspondante est définie, puis consulter `GET /api/providers`. Pour Experiential, la variable attendue est `EXPLABS_API_KEY`.

**Erreur 401/403** : vérifier le jeton de runtime et l'origine/host autorisé. Le jeton est injecté dans la page ; pour un appel direct, envoyer `X-Agent-Token`. Ne pas désactiver le middleware pour contourner le problème.

**Erreur 429 ou 502** : contrôler le quota, le modèle choisi, l'URL de base et la disponibilité du provider. Les détails renvoyés sont tronqués et ne contiennent pas de secret.

**Équipe IA refuse de démarrer** : il faut au moins deux modèles actifs sur des providers connectés. Vérifier `GET /api/models` (`team_ready`) et activer les modèles voulus.

**Skill introuvable ou installation refusée** : vérifier la présence de `SKILL.md`, la source autorisée, le catalogue et l'état d'autorisation. Les skills sont installés désactivés.

**MCP ne se connecte pas** : seul `stdio` est opérationnel ; vérifier la commande et ses arguments. Une URL SSE est acceptée à la création mais la connexion échouera volontairement.

**Mojibake** : tous les fichiers documentaires doivent être écrits en UTF-8. Vérifier l'absence de séquences `Ã`, `Â` ou du caractère de remplacement avant de publier le guide. Les polices du PDF doivent couvrir le latin accentué.

## 12. Limites et évolutions

Le runtime est local-first et mono-processus pour les sessions d'équipe (threads en mémoire, snapshots persistés). Les évolutions prévues : stockage chiffré des secrets, mémoire sémantique PostgreSQL/pgvector, Redis, streaming complet, support SSE MCP, reprise des sessions après redémarrage et validation humaine renforcée des skills appris.

## 13. Changements reflétés dans cette génération

- Ajout de l'orchestration multi-agents (`orchestration.py`) et de ses routes `/api/agent-teams`.
- Ajout des mémoires privées/partagées (`agent_memories`) et de la persistance des sessions (`team_sessions`).
- Ajout du monitoring (`runtime_logs`, `/api/monitoring/*`) et du basculement automatique de modèle.
- Ajout de la gestion complète des modèles (`/api/models`) et de l'indicateur `team_ready`.
- Le chat ne propose plus de mode démo : un provider connecté est requis.
- Documentation des 42 routes, des 5 tables SQLite et des 40 tests.
