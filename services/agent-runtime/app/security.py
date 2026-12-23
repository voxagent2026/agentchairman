"""Protection de l'API locale : hôte, origine et jeton obligatoire sur /api/*."""
from __future__ import annotations

import hmac
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from .settings import Settings

TOKEN_HEADER = "X-Agent-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _host_only(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("["):
        return value.split("]", 1)[0] + "]"
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


class LocalSecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, settings: Settings) -> None:
        super().__init__(app)
        self.settings = settings
        self.hosts = {h.lower() for h in settings.allowed_hosts}
        self.origins = {o.rstrip("/").lower() for o in settings.allowed_origins}

    def _origin_ok(self, request: Request, origin: str) -> bool:
        origin = origin.rstrip("/").lower()
        if origin in self.origins:
            return True
        parts = urlsplit(origin)
        # Même origine : l'Origin doit correspondre exactement à l'en-tête Host de la requête.
        return parts.scheme in {"http", "https"} and parts.netloc == request.headers.get("host", "").lower()

    async def dispatch(self, request: Request, call_next):
        # 1) Anti DNS-rebinding : seuls les noms d'hôte autorisés sont servis.
        host = _host_only(request.headers.get("host", ""))
        if host not in self.hosts:
            return JSONResponse({"detail": "Hôte non autorisé"}, status_code=400)
        path = request.url.path
        if path.startswith("/api/"):
            # 2) Aucune page d'une autre origine ne peut piloter l'API.
            origin = request.headers.get("origin")
            if origin and not self._origin_ok(request, origin):
                return JSONResponse({"detail": "Origine non autorisée"}, status_code=403)
            if request.method == "OPTIONS" and self.origins:
                return await call_next(request)
            # 3) Jeton local obligatoire (injecté dans l'interface servie par le runtime).
            supplied = request.headers.get(TOKEN_HEADER, "")
            if not hmac.compare_digest(supplied.encode(), self.settings.api_token.encode()):
                return JSONResponse({"detail": "Jeton API local manquant ou invalide"}, status_code=401)
        return await call_next(request)
