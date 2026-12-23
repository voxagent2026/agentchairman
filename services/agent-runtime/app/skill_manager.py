from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SKILLS_DIR = BASE_DIR / "skills"
CATALOG_FILE = SKILLS_DIR / "catalog.json"


def _safe_name(value: str) -> str:
    name = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip()).strip(".-")
    if not name:
        raise ValueError("Nom de skill invalide")
    return name[:80]


def _read_manifest(path: Path) -> dict:
    text = (path / "SKILL.md").read_text(encoding="utf-8")
    name = path.name
    description = "Skill importé depuis une source externe."
    match = re.search(r"^name:\s*(.+)$", text, re.MULTILINE | re.IGNORECASE)
    if match:
        name = match.group(1).strip().strip('"\'')
    match = re.search(r"^description:\s*(.+)$", text, re.MULTILINE | re.IGNORECASE)
    if match:
        description = match.group(1).strip().strip('"\'')
    return {"name": name, "description": description, "path": str(path), "files": len(list(path.rglob("*")))}


def list_skills() -> list[dict]:
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    result = []
    for directory in sorted(SKILLS_DIR.iterdir()):
        if directory.is_dir() and (directory / "SKILL.md").exists():
            item = _read_manifest(directory)
            item["id"] = directory.name
            item["enabled"] = _enabled(directory.name)
            result.append(item)
    return result


def _enabled(skill_id: str) -> bool:
    if not CATALOG_FILE.exists():
        return False
    data = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    return bool(data.get(skill_id, {}).get("enabled", False))


def _save_catalog(skill_id: str, source: str, enabled: bool = False) -> None:
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(CATALOG_FILE.read_text(encoding="utf-8")) if CATALOG_FILE.exists() else {}
    data[skill_id] = {"source": source, "enabled": enabled, "imported_at": datetime.now(timezone.utc).isoformat()}
    CATALOG_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def set_enabled(skill_id: str, enabled: bool) -> dict:
    if not (SKILLS_DIR / skill_id / "SKILL.md").exists():
        raise FileNotFoundError("Skill introuvable")
    data = json.loads(CATALOG_FILE.read_text(encoding="utf-8")) if CATALOG_FILE.exists() else {}
    data.setdefault(skill_id, {})["enabled"] = enabled
    CATALOG_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return next(skill for skill in list_skills() if skill["id"] == skill_id)


_scm_tokens: dict[str, str] = {}


def connect_scm(provider: str, token: str) -> dict[str, str]:
    if provider not in {"github", "gitlab"}:
        raise ValueError("SCM inconnu")
    if not token.strip():
        raise ValueError("Le token est obligatoire")
    _scm_tokens[provider] = token.strip()
    return {"provider": provider, "connected": True}


def scm_status() -> list[dict[str, object]]:
    return [{"provider": name, "connected": bool(_scm_tokens.get(name) or os.getenv(f"{name.upper()}_TOKEN", "").strip())} for name in ("github", "gitlab")]


def _scm_token(host: str) -> str:
    provider = "gitlab" if "gitlab" in host else "github"
    return _scm_tokens.get(provider) or os.getenv(f"{provider.upper()}_TOKEN", "").strip()


def _github_parts(url: str) -> tuple[str, str, str | None]:
    parsed = urllib.parse.urlparse(url)
    if parsed.netloc not in {"github.com", "www.github.com"}:
        raise ValueError("URL GitHub non autorisée")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        raise ValueError("URL GitHub incomplète")
    return parts[0], parts[1].removesuffix(".git"), parts[3] if len(parts) >= 4 and parts[2] == "tree" else None


def _resolve_source(url: str) -> tuple[str, str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.netloc in {"github.com", "www.github.com"}:
        owner, repo, _ = _github_parts(url)
        return f"https://github.com/{owner}/{repo}.git", f"{owner}-{repo}"
    if parsed.netloc in {"gitlab.com", "www.gitlab.com"}:
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) < 2:
            raise ValueError("URL GitLab incomplete")
        owner, repo = parts[0], parts[1].removesuffix(".git")
        return f"https://gitlab.com/{owner}/{repo}.git", f"{owner}-{repo}"
    if parsed.netloc == "skills.sh" or parsed.netloc.endswith(".skills.sh"):
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2:
            owner, repo = parts[0], parts[1]
            return f"https://github.com/{owner}/{repo}.git", f"{owner}-{repo}"
        raise ValueError("URL skills.sh attendue : https://skills.sh/<owner>/<repo>/<skill>")
    raise ValueError("Seules les URLs github.com et skills.sh sont acceptées")


def import_skill(url: str, requested_name: str | None = None) -> dict:
    repo_url, fallback_name = _resolve_source(url)
    name = _safe_name(requested_name or fallback_name)
    target = SKILLS_DIR / name
    if target.exists():
        raise FileExistsError(f"Le skill '{name}' existe déjà")
    with tempfile.TemporaryDirectory() as temp:
        archive_url = repo_url.replace("https://github.com/", "https://codeload.github.com/").removesuffix(".git") + "/zip/refs/heads/main"
        archive = Path(temp) / "skill.zip"
        try:
            urllib.request.urlretrieve(archive_url, archive)
        except Exception:
            archive_url = archive_url.replace("/heads/main", "/heads/master")
            urllib.request.urlretrieve(archive_url, archive)
        with zipfile.ZipFile(archive) as bundle:
            root = Path(temp) / "extracted"
            _safe_extract(bundle, root)
        manifests = list((Path(temp) / "extracted").rglob("SKILL.md"))
        if not manifests:
            raise ValueError("Aucun fichier SKILL.md trouvé dans ce dépôt")
        source_dir = manifests[0].parent
        _copy_skill(source_dir, target)
    _save_catalog(name, url, enabled=False)
    return next(skill for skill in list_skills() if skill["id"] == name)



def search_web(query: str, limit: int = 6) -> list[dict]:
    """Recherche web legere, sans executer le contenu trouv?."""
    encoded = urllib.parse.quote_plus(query)
    request = urllib.request.Request(
        f"https://html.duckduckgo.com/html/?q={encoded}",
        headers={"User-Agent": "Agent-Chairman/0.6 (+local)"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            html = response.read(1_500_000).decode("utf-8", errors="replace")
    except Exception as exc:
        return [{"error": f"Recherche web indisponible : {exc}"}]
    results = []
    for match in re.finditer(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
        url = re.sub(r"<[^>]+>", "", match.group(1))
        title = re.sub(r"<[^>]+>", "", match.group(2))
        title = re.sub(r"\s+", " ", title).strip()
        if url.startswith("//"):
            url = "https:" + url
        results.append({"name": title, "url": url, "source": "Web"})
        if len(results) >= limit:
            break
    return results


def research_skills(query: str, provider_id: str | None = None, limit: int = 8) -> dict:
    """Cherche des capacites sur le web et GitHub, puis demande une synthese au modele.

    La fonction ne clone, n'installe et n'execute aucune source externe.
    """
    query = query.strip()
    if len(query) < 3:
        raise ValueError("Decris la competence recherchee (3 caracteres minimum)")
    web = search_web(f"{query} skill AI agent capability", max(3, limit // 2))
    github = search_github(query, max(3, limit // 2))
    candidates = [x for x in web + github if not x.get("error")]
    errors = [x["error"] for x in web + github if x.get("error")]
    analysis = None
    model = None
    if provider_id and candidates:
        from .providers import chat as provider_chat
        evidence = "\n".join(f"- {x.get('source')}: {x.get('name')} ? {x.get('url')}" for x in candidates[:limit])
        prompt = f"""Tu es le chercheur de skills d'Agent Chairman. Analyse uniquement les candidats observes ci-dessous pour le besoin : {query}

Candidats :
{evidence}

Reponds en francais avec : 1) recommandation classee, 2) raisons, 3) risques et verifications manquantes, 4) prochaine action. N'invente aucune information absente. Rappelle qu'aucune installation ou activation n'a ete effectuee."""
        analysis, model, _usage = provider_chat(provider_id, prompt)
    return {"query": query, "results": candidates[:limit], "errors": errors, "analysis": analysis, "model": model, "install_ready": False}

def search_github(query: str, limit: int = 8) -> list[dict]:
    encoded = urllib.parse.quote(f"{query} filename:SKILL.md")
    request = urllib.request.Request(f"https://api.github.com/search/code?q={encoded}&per_page={limit}", headers={"Accept": "application/vnd.github+json", "User-Agent": "Agent-Chairman", **({"Authorization": f"Bearer {_scm_token('github.com')}"} if _scm_token("github.com") else {})})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        return [{"error": f"Recherche GitHub indisponible : {exc}"}]
    return [{"name": item.get("name", "SKILL.md"), "repository": item.get("repository", {}).get("full_name", ""), "url": item.get("html_url", ""), "source": "GitHub"} for item in payload.get("items", [])]
def _validate_source(source: str, kind: str) -> tuple[str, str]:
    source = source.strip()
    if not source:
        raise ValueError("Source de skill vide")
    if kind == "git" or (kind == "auto" and (source.endswith(".git") or source.startswith(("https://github.com/", "https://gitlab.com/", "git@github.com:", "ssh://")) or Path(source).exists())):
        name = _safe_name(Path(urllib.parse.urlparse(source).path).stem or source.rsplit("/", 1)[-1].removesuffix(".git"))
        return "git", name
    if kind in {"python", "pip"} or (kind == "auto" and source.startswith(("pip:", "pypi:"))):
        package = source.split(":", 1)[1].strip() if ":" in source else source
        return "python", _safe_name(package.split("[", 1)[0].replace("==", "-"))
    if kind == "npm" or (kind == "auto" and not source.startswith(("http://", "https://", "git@", "ssh://"))):
        package = source.removeprefix("npm:").strip()
        return "npm", _safe_name(package.replace("@", "-").replace("/", "-"))
    raise ValueError("Source non reconnue : utilise une URL Git, un package Python/PyPI ou un package npm")


def _copy_skill(source_dir: Path, target: Path) -> None:
    """Copie un skill en refusant les liens symboliques (ils pourraient pointer hors du depot)."""
    for item in [source_dir, *source_dir.rglob("*")]:
        if item.is_symlink():
            raise ValueError(f"Lien symbolique refuse dans le skill : {item.name}")
    shutil.copytree(source_dir, target, symlinks=True)


def _safe_extract(archive, root: Path) -> None:
    """Extraction protegee contre le 'zip slip' (chemins absolus ou ../)."""
    root = root.resolve()
    if isinstance(archive, zipfile.ZipFile):
        for member in archive.namelist():
            dest = (root / member).resolve()
            if dest != root and root not in dest.parents:
                raise ValueError(f"Chemin dangereux dans l'archive : {member}")
        archive.extractall(root)
    else:
        archive.extractall(root, filter="data")


def _find_skill_root(root: Path) -> Path:
    manifests = list(root.rglob("SKILL.md"))
    if not manifests:
        raise ValueError("Aucun fichier SKILL.md trouvé dans cette source")
    return manifests[0].parent


def _npm_command() -> str:
    """Trouve npm/npm.cmd même lorsque le service a un PATH minimal."""
    candidates = [shutil.which("npm"), shutil.which("npm.cmd"), os.getenv("NPM_CMD")]
    candidates += [r"C:\Program Files\AutoClaw\resources\node\npm.cmd", r"C:\Program Files\nodejs\npm.cmd"]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return "npm"


def _subprocess_env() -> dict[str, str]:
    """Environnement non interactif pour git et npm (evite tout blocage sur des credentials)."""
    env = dict(os.environ)
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "echo", "GCM_INTERACTIVE": "never", "GIT_SSH_COMMAND": "ssh -o BatchMode=yes", "npm_config_yes": "true"})
    return env


def install_skill(source: str, kind: str = "auto", requested_name: str | None = None) -> dict:
    resolved_kind, fallback_name = _validate_source(source, kind)
    name = _safe_name(requested_name or fallback_name)
    target = SKILLS_DIR / name
    if target.exists():
        raise FileExistsError(f"Le skill '{name}' existe déjà")
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        if resolved_kind == "git":
            checkout = work / "checkout"
            token = _scm_token(urllib.parse.urlparse(source).netloc)

            def _clone(extra: list[str]):
                cmd = ["git", "clone", "--depth", "1"] + extra + [source, str(checkout)]
                return subprocess.run(cmd, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, env=_subprocess_env())

            result = _clone(["-c", f"http.extraheader=Authorization: Bearer {token}"] if token else [])
            if result.returncode != 0 and token:
                # Le token peut etre invalide ou inutile pour un depot public : deuxieme essai sans en-tete.
                result = _clone([])
            if result.returncode != 0:
                raise RuntimeError((result.stderr or "").strip() or "git clone a echoue")
            source_dir = _find_skill_root(checkout)
        else:
            if resolved_kind == "python":
                if Path(source).is_file() and Path(source).suffix.lower() in {".whl", ".zip", ".tar", ".gz"}:
                    result = subprocess.CompletedProcess([], 0, "", "")
                    shutil.copy2(source, work / Path(source).name)
                else:
                    result = subprocess.run([sys.executable, "-m", "pip", "download", "--no-deps", "--disable-pip-version-check", "--dest", str(work), source.removeprefix("pip:").removeprefix("pypi:")], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, env=_subprocess_env())
                error_text = "pip download a echoue"
            else:
                result = subprocess.run([_npm_command(), "pack", source, "--ignore-scripts", "--pack-destination", str(work)], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, env=_subprocess_env())
                error_text = "npm pack a echoue"
            if result.returncode != 0:
                raise RuntimeError(result.stderr.strip() or error_text)
            archives = [x for x in work.iterdir() if x.suffix.lower() in {".tgz", ".whl", ".zip", ".tar", ".gz"}]
            if not archives:
                raise RuntimeError(f"{resolved_kind} n'a produit aucun package")
            extract = work / "package"
            archive_path = archives[0]
            if archive_path.suffix.lower() in {".whl", ".zip"}:
                with zipfile.ZipFile(archive_path) as archive:
                    _safe_extract(archive, extract)
            else:
                with tarfile.open(archive_path, "r:*") as archive:
                    _safe_extract(archive, extract)
            source_dir = _find_skill_root(extract)
        _copy_skill(source_dir, target)
    _save_catalog(name, source, enabled=False)
    return next(skill for skill in list_skills() if skill["id"] == name)