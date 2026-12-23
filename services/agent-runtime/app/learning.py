from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .database import connection, init_db

SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"


def _slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return slug[:70] or "skill-sans-nom"


def learn_from_text(source_type: str, title: str, content: str, source_uri: str | None = None, generator: str | None = None) -> dict:
    if not title.strip() or not content.strip():
        raise ValueError("Le titre et le contenu sont obligatoires")
    if source_type not in {"website", "documentation", "pdf", "image", "video", "file", "text"}:
        raise ValueError("Type de source non pris en charge")
    init_db()
    with connection() as db:
        source = db.execute("INSERT INTO learning_sources(source_type, source_uri, title, content) VALUES (?, ?, ?, ?)", (source_type, source_uri, title.strip(), content.strip()))
        source_id = source.lastrowid
        slug = _slug(title)
        base = slug
        index = 2
        while db.execute("SELECT 1 FROM learned_skills WHERE slug = ?", (slug,)).fetchone():
            slug = f"{base}-{index}"
            index += 1
        description = f"Skill brouillon appris depuis une source {source_type}" + (f", genere par {generator}." if generator else ".")
        gen_line = f"generated_by: {generator}\n" if generator else ""
        skill_dir = SKILLS_DIR / slug
        skill_dir.mkdir(parents=True, exist_ok=True)
        skill_md = f"""---\nname: {title.strip()}\ndescription: {description}\nstatus: draft\nsource_type: {source_type}\n{gen_line}---\n\n# {title.strip()}\n\n## Source\n\n{source_uri or 'Contenu fourni localement'}\n\n## Connaissances extraites\n\n{content.strip()}\n\n## Statut\n\nCe skill est un brouillon. Il doit etre teste et valide avant activation.\n"""
        (skill_dir / "SKILL.md").write_text(skill_md, encoding="utf-8")
        row = db.execute("INSERT INTO learned_skills(slug, name, description, source_id, skill_path) VALUES (?, ?, ?, ?, ?)", (slug, title.strip(), description, source_id, str(skill_dir))).lastrowid
        return {"id": row, "slug": slug, "name": title.strip(), "description": description, "source_type": source_type, "status": "draft", "path": str(skill_dir), "source_id": source_id}


def list_learned_skills() -> list[dict]:
    init_db()
    with connection() as db:
        rows = db.execute("SELECT id, slug, name, description, source_id, status, skill_path, created_at FROM learned_skills ORDER BY id DESC").fetchall()
        return [dict(row) for row in rows]


def fetch_url_text(url: str, limit: int = 20000) -> str:
    """Recupere le texte lisible d'une page web (sans dependance externe)."""
    import html as _html
    import urllib.request

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("URL http(s) attendue")
    request = urllib.request.Request(url, headers={"User-Agent": "Agent-Chairman/0.6 (+local)", "Accept": "text/html,text/plain"})
    with urllib.request.urlopen(request, timeout=20) as response:
        raw = response.read(2_000_000).decode("utf-8", errors="replace")
    raw = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
    text = re.sub(r"(?s)<[^>]+>", " ", raw)
    text = _html.unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return text[:limit]


SKILL_PROMPT = """Tu es Agent Chairman, un agent local-first. Transforme la source fournie en une competence reutilisable et actionnable.

Reponds UNIQUEMENT en Markdown, en francais, avec exactement ces sections :
## Objectif
## Quand l'utiliser
## Etapes
## Exemples
## Limites et precautions

Sois concret, concis et factuel. N'invente pas de donnees absentes de la source.

Type de source : {source_type}
Source : {source_uri}

Contenu de la source :
{content}
"""


def learn_with_model(provider_id: str, source_type: str, title: str, content: str, source_uri: str | None = None) -> dict:
    """Utilise le modele d'un provider connecte pour rediger un skill brouillon a partir d'une source."""
    from .providers import chat as provider_chat

    if not content or len(content.strip()) < 20:
        raise ValueError("Contenu insuffisant pour generer un skill")
    prompt = SKILL_PROMPT.format(source_type=source_type, source_uri=source_uri or "(fourni localement)", content=content.strip()[:14000])
    reply, model, _usage = provider_chat(provider_id, prompt)
    if not reply or len(reply.strip()) < 20:
        raise ValueError("Le modele n'a pas produit de contenu exploitable")
    skill = learn_from_text(source_type, title, reply, source_uri, generator=model)
    skill["generated_by"] = model
    return skill
