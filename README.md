# MBRIO — Intelligence that remembers

**MBRIO** is a privacy-first, local-first personal AI assistant with a persistent,
inspectable memory engine. It is not a conventional chatbot: conversations, memories
and inference stay on your device, and every stored memory can be searched, edited,
approved or deleted by you.

Built by **Ignesh Sri Vacchav** — B.Tech CSE (AI), SRM Ramapuram, Chennai.

![MBRIO home](docs/screenshots/home.png)

| Memory graph | Retrieval inspector |
|---|---|
| ![Memory graph](docs/screenshots/memory-graph.png) | ![Retrieval](docs/screenshots/retrieval.png) |
| Memory dashboard | Voice |
| ![Dashboard](docs/screenshots/memory-dashboard.png) | ![Voice](docs/screenshots/voice.png) |

![System status](docs/screenshots/system.png)

> Labelled demo screens based on the actual UI (fictional data).

## Architecture

```
React + TypeScript + Tailwind (Vite)     src/            chat · memory · graph · inspector · system · settings
        │  /api (SSE streaming)
Python + FastAPI                          backend/        separate inference / memory / system modules
        ├── Ollama adapter                inference.py    local models only, graceful fallback
        ├── Memory engine                 memory.py       extraction, dedupe, conflicts, provenance
        ├── Local embeddings              embeddings.py   deterministic hashed TF-IDF vectors (stdlib)
        └── SQLite                        db.py           conversations, messages, memories, settings
Legacy CLI (preserved)                    mbrio/          original stdlib assistant + dashboard
```

## Features

- **Chat** — streaming responses (SSE), multiple sessions, history, edit/copy, voice in/out.
- **Local AI engine** — Ollama integration with model configuration, health/model detection,
  offline operation. If no model is available MBRIO says so and answers only from stored
  memory — it never fakes inference and never silently calls a cloud provider.
- **Persistent memory** — four types (short-term, long-term, preference, project) in SQLite,
  surviving restarts/reboots, with source, confidence and timestamps.
- **Semantic retrieval** — local embeddings + cosine similarity, relevance ranking, thresholding,
  context injection of only relevant memories. The **Retrieval Inspector** shows the query vector,
  ranked scores, best cosine similarity and embedding heatmaps from the actual vectors.
- **Memory intelligence** — extraction candidates from conversation, duplicate detection,
  contradiction flagging, and **user approval** before anything is stored as fact.
- **Memory dashboard & graph** — categories, search, edit/delete, retention, activity timeline,
  plus a similarity graph of real memories with click-to-inspect communities.
- **Voice** — waveform overlay with timer and live transcript; send to chat or save as memory.
  Browser speech built in; Whisper/Piper local integration points below.
- **System status** — active model, Ollama availability, CPU/RAM/storage, DB size, network.
- **Privacy** — local by default, no telemetry, no API keys, export/delete everything,
  network transparency (only optional target: your own Ollama).

## Run it

```bash
# Backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python backend/main.py            # http://127.0.0.1:8000  (docs at /docs)

# Frontend (new terminal)
npm install && npm run dev                  # http://localhost:5173

# Optional local model
ollama serve && ollama pull llama3.2:3b     # embeddings: ollama pull nomic-embed-text
```

Without the backend, the frontend runs in a clearly-labelled demo fallback
(localStorage memory, same semantic retrieval) — used for previews.

Legacy CLI still works: `python3 -m mbrio`.

## API (selected)

`POST /api/chat` (SSE) · `GET/POST/DELETE /api/conversations` · `GET/POST/PATCH/DELETE /api/memories`
· `GET /api/memories/search|graph|inspect` · `POST /api/memories/extract`
· `GET /api/system|settings|export` · `PUT /api/settings` · `DELETE /api/data`

## Raspberry Pi

- Pi 4/5, 4 GB: `llama3.2:1b` or `qwen2.5:1.5b`; 8 GB: `llama3.2:3b`.
- SQLite + hashed embeddings are featherweight; the DB file is chmod 600.
- Run backend under systemd, frontend as a static build (`npm run build`) behind any static server.
- Voice locally: Whisper.cpp for recognition, Piper for synthesis — wire them behind
  `/api/chat` by replacing the browser speech layer; no cloud required.

## Tests

```bash
.venv/bin/pip install httpx pytest
.venv/bin/python -m pytest tests/test_backend.py -q   # persistence, semantic search, dedupe,
                                                      # conflicts, extraction approval, graph,
                                                      # inspector, streaming fallback, recovery
python3 -m unittest discover -s tests -p 'test_mbrio.py'  # legacy CLI
npm run build                                          # typecheck + production build
```

## Honest limitations

- No Ollama model ships with the repo; without one, replies are memory-grounded fallback, labelled as such.
- Built-in embeddings are deterministic hashed TF-IDF vectors (offline, no download);
  Ollama `nomic-embed-text` can replace them for stronger semantics.
- Browser speech recognition may use the browser vendor's service; use Whisper for fully local voice.
- Single-user local app: no accounts/auth — it is designed to run on your own device/LAN.

## License

MIT — see [LICENSE](LICENSE).
