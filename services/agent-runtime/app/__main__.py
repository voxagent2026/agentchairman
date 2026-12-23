"""Lancement : python -m app [--host 127.0.0.1] [--port 8778]"""
from __future__ import annotations

import argparse
import os


def main() -> None:
    from .settings import load_settings

    base = load_settings()
    parser = argparse.ArgumentParser(prog="python -m app", description="Runtime Agent Chairman")
    parser.add_argument("--host", default=base.host, help=f"adresse d'écoute (défaut : {base.host})")
    parser.add_argument("--port", type=int, default=base.port, help=f"port d'écoute (défaut : {base.port})")
    args = parser.parse_args()
    os.environ["AGENT_HOST"] = args.host
    os.environ["AGENT_PORT"] = str(args.port)
    if args.host in {"0.0.0.0", "::"}:
        print("ATTENTION : écoute sur toutes les interfaces. Ajoute le nom/IP utilisé dans AGENT_ALLOWED_HOSTS.")
    import uvicorn

    print(f"Agent Chairman : http://{'127.0.0.1' if args.host in {'0.0.0.0', '::'} else args.host}:{args.port}")
    uvicorn.run("app.main:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
