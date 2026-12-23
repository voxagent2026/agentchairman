---
name: tsserver
description: Skill brouillon appris depuis une source website, généré par nemotron-3-ultra-550b-a55b.
status: draft
source_type: website
generated_by: nemotron-3-ultra-550b-a55b
---

# tsserver

## Source

https://bellard.org/ts_server/

## Connaissances extraites

## Objectif
Deployer et utiliser TextSynth Server (ts_server) : un serveur web monobinaire fournissant une API REST/JSON et WebSocket pour faire tourner localement des modeles LLM, diffusion, audio et embeddings sans dependances Python.

## Quand l'utiliser
- Besoin d'inference locale (CPU/GPU) pour generation de texte, chat, traduction, classification, generation d'images (Stable Diffusion), transcription audio (Whisper), synthese vocale (Parler-TTS) ou embeddings.
- Contrainte de simplicite d'installation (binaire unique, pas de Python).
- Exigence de performances elevees : quantification 8/4/3 bits evaluee, batching dynamique, echantillonnage spéculatif, contrainte de sortie via grammaire BNF ou schema JSON.
- Usage non commercial (version gratuite) ; usage commercial = contact obligatoire.

## Etapes
1. **Telecharger** le binaire selon l'OS :
   - Linux : `ts_server_free-2025-03-09.tar.gz`
   - Windows : `ts_server_free-2024-09-30-win64.zip`
2. **Decompresser** et placer l'executable `ts_server` dans le PATH.
3. **Telecharger les modeles** souhaites depuis la liste fournie (fichiers `.bin` quantifies q4/q8/q3) ; verifier les licences (certains modeles interdisent l'usage commercial).
4. **Lancer le serveur** :
   ```
   ts_server -m <model.bin> [options]
   ```
   Options courantes : `-p <port>` (defaut 8080), `-T <threads>`, `--cuda` (GPU), `--cpu-offload`, `--speculative` (echantillonnage spéculatif), `--grammar <bnf|json>`.
5. **Tester via GUI integree** : ouvrir `http://localhost:8080` dans un navigateur.
6. **Utiliser l'API REST** (exemples) :
   - Completion : `POST /v1/completions` avec `{ "prompt": "...", "max_tokens": 100, "temperature": 0.7 }`
   - Chat : `POST /v1/chat/completions` (format OpenAI compatible)
   - Embeddings : `POST /v1/embeddings`
   - Image : `POST /v1/images/generations`
   - Audio transcription : `POST /v1/audio/transcriptions` (multipart)
   - Speech synthesis : `POST /v1/audio/speech`
   - WebSocket temps reel : `ws://localhost:8080/v1/audio/transcriptions/stream` et `ws://localhost:8080/v1/chat/stream`
7. **Outils CLI fournis** pour tests rapides :
   - `ts_test` (generation texte, benchmarks)
   - `ts_chat` (session chat interactive)
   - `ts_sd` (generation image Stable Diffusion)
   - `ts_audiototext` (transcription fichier audio)

## Exemples
- **Demarrer Llama-3.1-8B-q4 sur GPU (RTX 4090) port 8080** :
  ```
  ts_server -m llama3.1_8B_q4.bin --cuda -p 8080
  ```
- **Generation texte via curl** :
  ```
  curl -X POST http://localhost:8080/v1/completions \
    -H "Content-Type: application/json" \
    -d '{"prompt":"Explique la quantification 4 bits en une phrase.","max_tokens":80,"temperature":0.7}'
  ```
- **Chat avec contrainte JSON schema** :
  ```
  ts_server -m mistral_7B_instruct_q4.bin --cuda --grammar schema.json
  ```
- **Transcription temps reel (WebSocket)** : connecter un client WebSocket a `ws://localhost:8080/v1/audio/transcriptions/stream` et envoyer des chunks audio PCM 16kHz mono.

## Limites et precautions
- **Licence** : version gratuite = usage non commercial uniquement. Modeles OPT, Vicuna, NLLB200 interdits en commercial ; BLOOM, Stable Diffusion, Llama 2/3/3.1 autorises avec restrictions. Verifier chaque modele.
- **RAM/VRAM** : taille disque ~ RAM necessaire (CPU ou GPU). Modeles > 24 Go (ex. llama3.1_405B_q4 232 Go) necessitent offloading CPU ou multi-GPU.
- **Quantification** : q4/q3 legere degradation possible vs q8/fp16 ; les benchmarks fournis (lambada, hellaswag, MMLU) permettent de choisir.
- **WebSocket audio** : experimental, peut evoluer.
- **Pas de Python** : pas d'ecosysteme HuggingFace direct (tokenizers, pipelines) ; conversion modeles via utilitaires fournis.
- **Benchmarks** : mesures sur Epyc 7313 (16 threads) et RTX A6000/4090 ; performances reelles dependent du materiel, batch size, longueur contexte.
- **Mise a jour** : binaire et modeles versionnes par date ; pas de gestionnaire de paquets auto.

## Statut

Ce skill est un brouillon. Il doit ?tre test? et valid? avant activation.
