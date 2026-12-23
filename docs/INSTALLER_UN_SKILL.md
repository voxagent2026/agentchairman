# Installer et apprendre un skill ? Agent Chairman

Guide concret : ce qui se passe, comment installer, comment activer.

## 1. Principe

Un **skill** est un dossier contenant un fichier `SKILL.md` (frontmatter + contenu).
L'agent possede un pipeline unique :

```
source -> extraction -> normalisation -> skill brouillon -> tests -> validation -> activation
```

Regles de securite appliquees :
- tout skill installe ou appris est **desactive par defaut** ;
- les packages npm sont installes avec `--ignore-scripts` (aucun `preinstall`/`postinstall`) ;
- aucun skill externe n'est execute automatiquement ;
- l'activation est une action humaine explicite.

## 2. Trois facons d'obtenir un skill

### A. Depuis un depot Git (GitHub / GitLab)

Interface : onglet **Skills** -> carte *Installer* -> type `Depot Git` -> URL -> *Installer le skill*.

API :

```bash
curl -H "X-Agent-Token: $AGENT_API_TOKEN" -X POST http://127.0.0.1:8778/api/skills/import \
  -H "Content-Type: application/json" \
  -d '{"url":"https://github.com/owner/repo","kind":"git"}'
```

Ce qui se passe :
1. `git clone --depth 1` du depot dans un dossier temporaire (non interactif) ;
2. recherche du premier `SKILL.md` ;
3. copie dans `skills/<nom>` ;
4. enregistrement dans `skills/catalog.json` avec `enabled: false`.

### B. Depuis npm

```bash
curl -H "X-Agent-Token: $AGENT_API_TOKEN" -X POST http://127.0.0.1:8778/api/skills/import \
  -H "Content-Type: application/json" \
  -d '{"url":"nom-du-package","kind":"npm"}'
```

`npm pack <package> --ignore-scripts` puis extraction et recherche du `SKILL.md`.

### C. Depuis une archive web / skills.sh

```bash
curl -H "X-Agent-Token: $AGENT_API_TOKEN" -X POST http://127.0.0.1:8778/api/skills/import \
  -H "Content-Type: application/json" \
  -d '{"url":"https://skills.sh/owner/repo/skill","kind":"web"}'
```

## 3. Apprendre un skill avec le modele d'un provider

C'est la voie "IA" : le modele redige lui-meme le skill a partir d'une source.

Interface : onglet **Apprentissage** :
1. choisis le *Type de source* ;
2. saisis un *Titre* ;
3. colle le *Contenu extrait*, **ou** mets une URL et laisse le contenu vide ;
4. choisis le *Provider pour la generation IA* ;
5. clique **Generer avec l'IA**.

API :

```bash
curl -H "X-Agent-Token: $AGENT_API_TOKEN" -X POST http://127.0.0.1:8778/api/learning/ai \
  -H "Content-Type: application/json" \
  -d '{"source_type":"documentation","title":"Organiser ses notes","content":"...","provider":"experiential"}'
```

Detail du traitement :
1. si `content` est vide et `source_uri` est une URL http(s), la page est recuperee et son texte extrait ;
2. le modele du provider recoit un prompt qui impose les sections
   `Objectif / Quand l'utiliser / Etapes / Exemples / Limites et precautions` ;
3. la reponse est stockee en `SKILL.md` avec `status: draft` et `generated_by: <modele>` ;
4. le skill reste **desactive**.

Si aucun provider n'est connecte, l'API repond `503` avec un message explicite.

## 4. Brouillon manuel (sans IA)

Onglet **Apprentissage** -> remplis le contenu -> **Brouillon manuel**.

```bash
curl -H "X-Agent-Token: $AGENT_API_TOKEN" -X POST http://127.0.0.1:8778/api/learning/skill \
  -H "Content-Type: application/json" \
  -d '{"source_type":"text","title":"Ma competence","content":"Contenu detaille..."}'
```

## 5. Voir, rechercher, activer

| Action | Interface | API |
|---|---|---|
| Lister les skills installes | onglet Skills | `GET /api/skills` |
| Lister les skills appris | onglets Apprentissage / Memoire | `GET /api/learning/skills` |
| Rechercher sur GitHub | onglet Skills -> *Rechercher* | `GET /api/skills/search?q=pdf` |
| Activer / desactiver | interrupteur de la carte | `PATCH /api/skills/{id}` `{"enabled":true}` |

Exemple d'activation :

```bash
curl -H "X-Agent-Token: $AGENT_API_TOKEN" -X PATCH http://127.0.0.1:8778/api/skills/total-recall \
  -H "Content-Type: application/json" -d '{"enabled":true}'
```

## 6. Connections requises

- GitHub / GitLab : onglet **Connexions**, ou `GITHUB_TOKEN` / `GITLAB_TOKEN` dans `.env`
  (utile pour les depots prives et la recherche de code authentifiee).
- Providers : onglet **Providers**, ou cles dans `.env` (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`,
  `GEMINI_API_KEY`, `XAI_API_KEY`, `EXPLABS_API_KEY`, `CUSTOM_API_KEY` + `CUSTOM_BASE_URL`...).

## 7. Emplacements sur disque

```
services/agent-runtime/
  skills/<nom-du-skill>/SKILL.md     <- skills installes
  skills/catalog.json                <- etat enabled/disabled + source + date
  data/agent_chairman.sqlite3        <- sources et skills appris
```

## 8. Depannage

| Symptome | Cause | Solution |
|---|---|---|
| L'installation reste bloquee | Git Credential Manager attend une saisie | Corrige : les clones tournent desormais avec `GIT_TERMINAL_PROMPT=0`, `GCM_INTERACTIVE=never`, `GIT_ASKPASS=echo` et `stdin` ferme |
| `502 git clone a echoue` | depot inexistant ou reseau | verifie l'URL ; un second essai sans token est deja effectue automatiquement |
| `Aucun fichier SKILL.md trouve` | depot sans `SKILL.md` | choisis un depot conforme |
| `503` sur la generation IA | aucun provider connecte | connecte un provider dans l'onglet Providers |
| Recherche GitHub vide / limitee | limite de l'API non authentifiee | ajoute `GITHUB_TOKEN` |

## 9. Resume express

1. `GET /api/skills/search?q=...` pour trouver un depot.
2. `POST /api/skills/import` pour l'installer (reste desactive).
3. `PATCH /api/skills/{id}` pour l'activer apres verification.
4. Pour apprendre : `POST /api/learning/ai` avec le modele d'un provider connecte.
