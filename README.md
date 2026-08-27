# consus-ai

Voice assistant built with LangChain and LangGraph on top of MCP servers.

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

`consus-ai` is a single LLM agent that gets all of its capabilities from remote
**MCP servers**. There is no supervisor and there are no sub-agents: one agent,
one prompt, one flat list of tools. It uses:

- **LangChain / LangGraph** — the agent loop, checkpointed memory per session.
- **langchain-mcp-adapters** — loads the MCP servers' tools as LangChain tools.
- **OpenAI** — default LLM provider (swappable).
- **SpeechRecognition / Whisper / Kokoro** — voice input and text-to-speech output.

### MCP servers

| Server | What it does | Env var |
|---|---|---|
| stockear | stock, shopping list, supermarket discounts, price comparison | `STOCKEAR_MCP_URL` (+ `STOCKEAR_MCP_API_KEY`) |
| sv-sandwich | Scarlet/Violet sandwiches, official recipes, restaurant meals | `SV_SANDWICH_MCP_URL` |
| poke-collection | Pokémon info, evolution lines, recommended pokéballs | `POKE_COLLECTION_MCP_URL` |
| pokemon-go | raid catch CP (normal / weather boosted), active raid bosses, IV check | `POKEMON_GO_MCP_URL` |
| finance | *not available yet* — runs as local tools while `FINANCE_MCP_URL` is empty | `FINANCE_MCP_URL` |

Leaving a server's URL empty disables it: the agent boots without its tools
instead of failing.

### From tool result to UI

The Android client consumes an SSE stream of typed frames (`phase`, `ui_blocks`,
`event`, `token`, `done`, `error`). Nothing about that contract changed with the
move to MCP — but the frames are now derived **deterministically** from the tool
results instead of asking the LLM to emit them:

```
MCP tool result (raw JSON)
   → core/tool_events.py     TOOL_EVENTS[tool_name] → SemanticEvent
   → <module>/ui.py          SemanticEvent → UIBlock list
   → SSE  event: ui_blocks
```

`core/phase_messages.py` does the same for progress phrases: one tool name, one
phrase. To give a new tool a card in the app, add an entry to `TOOL_EVENTS` and a
builder in the matching `ui.py` — no prompt changes involved.

## Project layout

```
consus-ai/
├── src/
│   ├── assistant/          # the agent: prompt.py, agent.py, cli.py
│   ├── core/               # mcp.py, tool_events.py, agent_run.py, config, tracing, history
│   ├── stockear/           # models + ui blocks (tools live in the MCP server)
│   ├── poke_collection/    # models + ui blocks
│   ├── pokemon_go/         # models + ui blocks
│   ├── power_sandwiches/   # models + ui blocks
│   ├── finance/            # local tools + REST client, until its MCP exists
│   ├── api/                # FastAPI: /chat, /chat/stream, /health, sessions
│   ├── dsl/                # UIBlock schema shared with the client
│   └── voice/              # STT / TTS / VAD / wake word
├── examples/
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

There are three entry points. Pick the one you need.

### Text REPL

```powershell
py src/assistant/cli.py
```

Interactive prompt; it prints which MCP servers answered on boot. Type `salir` /
`exit` / `quit` or Ctrl+C to leave.

### Voice mode (wake word + agent + TTS)

```powershell
py src/main.py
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
| `GET` | `/health` | — | `{"status":"ok"}` plus per-MCP-server reachability (no auth) |
| `POST` | `/chat` | `text` *or* `audio`, `session_id?` | JSON `{response, session_id}` (markdown) |
| `POST` | `/chat/stream` | same | `text/markdown` chunked stream |

`session_id` maps to the agent's checkpointer thread, so subsequent calls with the same id share conversational memory.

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
