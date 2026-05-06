# consus-ai

Multi-agent voice assistant built with LangChain and LangGraph.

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

## Run the example

```powershell
python examples/simple_agent.py
```
