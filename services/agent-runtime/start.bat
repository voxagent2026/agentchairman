@echo off
rem Lance Agent Chairman (port/adresse : AGENT_PORT / AGENT_HOST dans .env ou variables d'environnement)
cd /d "%~dp0"
".venv\Scripts\python.exe" -m app %*
