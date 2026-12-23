# Architecture — Agent Chairman

## Objectif

Construire un agent IA robuste, local et cloud, pouvant être consommé par une application web, un backend Node.js/Spring Boot et plus tard une application mobile.

## Services prévus

```text
Client web/mobile
      |
API Gateway / backend métier (Node.js ou Spring Boot)
      |
agent-runtime (Python + LangGraph)
      |---- provider-gateway (LiteLLM)
      |---- memory-service (PostgreSQL + pgvector)
      |---- skill-service (skills versionnés + MCP)
      |---- workflow durable (Temporal, plus tard)
```

## Étapes de construction

1. API minimale et contrat de service.
2. Configuration et gestion sécurisée des providers BYOK.
3. Conversation avec un provider unique.
4. Mémoire de travail et mémoire utilisateur.
5. Skills versionnés avec permissions et sandbox.
6. Mémoire sémantique et mémoire épisodique.
7. Exécutions longues et reprise après erreur.
8. API publique stable pour web, Node.js, Spring Boot et mobile.

## Règles de sécurité

- Ne jamais exposer une clé provider au client.
- Ne jamais exécuter du code arbitraire dans le processus API.
- Toute action externe sensible doit être explicitement autorisée.
- Chaque skill doit déclarer ses outils et permissions.
- Les exécutions doivent être auditables.
