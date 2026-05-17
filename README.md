# consus-ai

Multi-agent voice assistant built with LangChain and LangGraph.

## Docker config
```
docker network create consus-network
docker network connect consus-network stockear-app
docker network connect consus-network poke-collection-app
docker compose build --no-cache && docker compose up -d --force-recreate
```

## Linux deps
```
sudo apt-get install -y espeak-ng libportaudio2 ffmpeg portaudio19-dev
```

## Overview

`consus-ai` is a Python project that orchestrates multiple specialized AI agents to act as a voice assistant. It uses:

- **LangChain** — LLM abstractions, tools, and integrations.
- **LangGraph** — agent orchestration as a state graph (supervisor + worker agents).
- **OpenAI** — default LLM provider (swappable).
- **SpeechRecognition / pyttsx3** — voice input and text-to-speech output.

## Project layout

```
consus-ai/
├── src/consus_ai/
│   ├── agents/      # Individual agent definitions
│   ├── graph/       # LangGraph state graphs (supervisor, multi-agent)
│   ├── tools/       # Tools agents can call
│   ├── voice/       # STT / TTS adapters
│   └── config.py    # Settings loaded from env
├── examples/
│   └── simple_agent.py   # Single-file OpenAI agent example
├── tests/
├── requirements.txt
├── pyproject.toml
└── .env.example
```

## Setup

# Create the virtual environment
```powershell
python -m venv .venv
```

Activate it (pick the line for your shell):
```powershell
# PowerShell
.\.venv\Scripts\Activate.ps1
```
```cmd
:: Windows cmd.exe
.\.venv\Scripts\activate.bat
```
```bash
# Git Bash / WSL / macOS / Linux
source .venv/Scripts/activate   # Windows
source .venv/bin/activate       # macOS / Linux
```

If PowerShell blocks `Activate.ps1` with an execution-policy error, run once:
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

Then install dependencies and configure API keys:
```powershell
pip install -r requirements.txt
copy .env.example .env
# then edit .env and set OPENAI_API_KEY
```

## Run modes

There are four entry points. Pick the one you need.

### Text REPL — supervisor (orchestrates all sub-agents)

```powershell
py src/supervisor/agent.py
```

Interactive prompt. Type `salir` / `exit` / `quit` or Ctrl+C to leave.

### Text REPL — stockear agent only (isolated testing)

```powershell
py src/stockear/agent.py
```

### Voice mode (wake word + supervisor + TTS)

```powershell
py src/voice/main.py
```

Listens continuously. Say the wake word (default `consus`) followed by your question. Ctrl+C to leave.

Relevant `.env` variables:

```dotenv
ASSISTANT_NAME=consus               # wake word
WAKE_WORD_VARIANTS=                 # optional CSV of fuzzy variants (overrides built-ins)
TTS_PROVIDER=ai                     # "ai" (OpenAI) | "pyttsx3" (local, default) | "kokoro" (local Kokoro-82M)
TTS_VOICE=alloy                     # OpenAI voice when TTS_PROVIDER=ai; kokoro voice (e.g. ef_dora) when TTS_PROVIDER=kokoro
STT_PROVIDER=openai                 # "openai" (default) | "local" (full local Whisper)
WAKE_WORD_PROVIDER=openai           # "openai" (default) | "local" (filter only)
WHISPER_LOCAL_MODEL=tiny            # tiny | base | small (when local STT is on)
```

### REST API (FastAPI)

```powershell
py src/api/main.py
```

Default bind: `127.0.0.1:8000`. Open `http://localhost:8000/docs` for Swagger UI.

Required `.env`:

```dotenv
API_KEY=tu-clave-secreta            # required — without it the server rejects requests
API_HOST=127.0.0.1                  # optional, default 127.0.0.1
API_PORT=8000                       # optional, default 8000
API_BASE_PATH=                      # optional — set to /consus/api when fronted by nginx
```

CORS is open to all origins (dev mode). Authentication is via the `X-API-Key` header.

#### Behind nginx at `/consus/api`

In production the API is exposed under the `/consus/api` base path. nginx strips
the prefix before proxying to the FastAPI upstream, and FastAPI is told about
the prefix via `API_BASE_PATH=/consus/api` so Swagger / OpenAPI URLs render
correctly.

1. Set `API_BASE_PATH=/consus/api` in `.env` on the host running the API.
2. Include `nginx/consus.conf` from your `server { ... }` block (adjust the
   upstream port if you changed `API_PORT`):

   ```nginx
   server {
       listen 80;
       server_name your.host;
       include /path/to/consus-ai/nginx/consus.conf;
   }
   ```

3. Reload nginx (`nginx -t && nginx -s reload`). The API is now reachable at
   `http://your.host/consus/api/health`, `http://your.host/consus/api/chat`,
   and Swagger UI at `http://your.host/consus/api/docs`.

**Endpoints:**

| Method | Path | Body (multipart/form-data) | Response |
|---|---|---|---|
| `GET` | `/health` | — | `{"status":"ok"}` (no auth) |
| `POST` | `/chat` | `text` *or* `audio`, `session_id?` | JSON `{response, session_id}` (markdown) |
| `POST` | `/chat/stream` | same | `text/markdown` chunked stream |

`session_id` maps to the supervisor's checkpointer thread, so subsequent calls with the same id share conversational memory.

**Examples:**

Text, blocking:
```bash
curl -X POST http://localhost:8000/chat \
  -H "X-API-Key: tu-clave-secreta" \
  -F "text=¿Cuántos cafés tengo?" \
  -F "session_id=demo"
```

Text, streamed:
```bash
curl -N -X POST http://localhost:8000/chat/stream \
  -H "X-API-Key: tu-clave-secreta" \
  -F "text=Listame todos los productos"
```

Audio (any format Whisper accepts — wav, mp3, m4a, etc.):
```bash
curl -X POST http://localhost:8000/chat \
  -H "X-API-Key: tu-clave-secreta" \
  -F "audio=@grabacion.wav"
```

## Logs

All run modes append reasoning, tool calls, tool results, and STT transcripts to `logs/consus.log`. Tail it live:

```powershell
Get-Content logs\consus.log -Wait -Tail 30
```
