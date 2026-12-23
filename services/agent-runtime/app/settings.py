"""Configuration réseau et sécurité du runtime (lue depuis l'environnement / .env)."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field

from . import providers as _providers  # noqa: F401  (charge le fichier .env local)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8778
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def _csv(name: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, "").split(",") if x.strip()]


def _port(value: str | None) -> int:
    try:
        port = int(value or DEFAULT_PORT)
    except ValueError as exc:
        raise ValueError(f"AGENT_PORT invalide : {value!r}") from exc
    if not 1 <= port <= 65535:
        raise ValueError(f"AGENT_PORT hors limites : {port}")
    return port


@dataclass
class Settings:
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    api_token: str = ""
    token_generated: bool = False
    allowed_hosts: list[str] = field(default_factory=list)
    allowed_origins: list[str] = field(default_factory=list)
    auto_model_failover: bool = True

    @property
    def url(self) -> str:
        host = "127.0.0.1" if self.host in {"0.0.0.0", "::"} else self.host
        return f"http://{host}:{self.port}"


def load_settings() -> Settings:
    host = os.getenv("AGENT_HOST", DEFAULT_HOST).strip() or DEFAULT_HOST
    port = _port(os.getenv("AGENT_PORT"))
    token = os.getenv("AGENT_API_TOKEN", "").strip()
    generated = not token
    if generated:
        token = secrets.token_urlsafe(32)
    hosts = set(LOCAL_HOSTS) | set(_csv("AGENT_ALLOWED_HOSTS"))
    if host not in {"0.0.0.0", "::"}:
        hosts.add(host)
    raw_failover = os.getenv("AGENT_AUTO_MODEL_FAILOVER", "true").strip().lower()
    failover = raw_failover not in {"0", "false", "off", "no"}
    return Settings(host, port, token, generated, sorted(hosts), _csv("AGENT_ALLOWED_ORIGINS"), failover)


settings = load_settings()
