"""Application settings, loaded from environment variables / .env.

Voice-module settings (TTS/STT/VAD/wake-word/etc.) live in voice/config.py.
This file holds only the consus-ai app concerns (MCP servers, mongo, langfuse, API).
"""
from dotenv import load_dotenv
import os
load_dotenv()


def divider():
    print("=" * 100)


def _mcp_server(url: str, headers: dict[str, str] | None = None) -> dict:
    """Normaliza un server MCP. Los headers con valor vacío se descartan."""
    return {
        "url": url,
        "headers": {k: v for k, v in (headers or {}).items() if v},
    }


class Config:
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    # Servidores MCP que exponen las capacidades del asistente. Un server con
    # `url` vacía queda deshabilitado (útil mientras finance no tiene MCP).
    mcp: dict[str, dict] = {
        "stockear": _mcp_server(
            os.getenv("STOCKEAR_MCP_URL", ""),
            {"x-api-key": os.getenv("STOCKEAR_MCP_API_KEY", "") or os.getenv("STOCKEAR_API_KEY", "")},
        ),
        "sv_sandwich": _mcp_server(os.getenv("SV_SANDWICH_MCP_URL", "")),
        "poke_collection": _mcp_server(
            os.getenv("POKE_COLLECTION_MCP_URL", ""),
            {"x-api-key": os.getenv("POKE_COLLECTION_MCP_API_KEY", "")},
        ),
        "pokemon_go": _mcp_server(
            os.getenv("POKEMON_GO_MCP_URL", ""),
            {"x-api-key": os.getenv("POKEMON_GO_MCP_API_KEY", "")},
        ),
        # Sin auth: sólo escucha en la LAN del servidor de medios
        "movie_fetch": _mcp_server(os.getenv("MOVIE_FETCH_MCP_URL", "")),
        # Gastos de portfolio. La api key es de la colección apiKeys de portfolio
        # (se crea en la pantalla API keys de portfolio): actúa como el dueño.
        "portfolio": _mcp_server(
            os.getenv("PORTFOLIO_MCP_URL", ""),
            {"x-api-key": os.getenv("PORTFOLIO_MCP_API_KEY", "")},
        ),
        "finance": _mcp_server(
            os.getenv("FINANCE_MCP_URL", ""),
            {"x-api-key": os.getenv("FINANCE_MCP_API_KEY", "")},
        ),
    }

    mcp_timeout: float = float(os.getenv("MCP_TIMEOUT", "120"))

    # Finance todavía no tiene MCP: sus tools se registran localmente contra el
    # backend REST. Cuando exista, se setea FINANCE_MCP_URL y esto se borra.
    finance = {
        "base_url": os.getenv("FINANCE_API_BASE_URL", ""),
        "api_key": os.getenv("FINANCE_API_KEY", ""),
        "mock": os.getenv("FINANCE_MOCK", "false").lower() == "true",
    }

    langchain = {
        "tracing": os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true",
        "api_key": os.getenv("LANGCHAIN_API_KEY", ""),
        "project": os.getenv("LANGCHAIN_PROJECT", "consus-ai"),
    }

    api = {
        "key": os.getenv("API_KEY", ""),
        "host": os.getenv("API_HOST", "127.0.0.1"),
        "port": int(os.getenv("API_PORT", "8000")),
        # Base path the API is mounted under when behind a reverse proxy
        # (e.g. nginx routes `/consus/...` to this service). Empty for direct dev runs.
        "base_path": os.getenv("API_BASE_PATH", "").rstrip("/"),
    }

    # TTS que expone la API (POST /chat/tts) para clientes sin voz propia, como el
    # panel ESP32. Es independiente de TTS_PROVIDER, que es del modo voz local.
    api_tts = {
        "model": os.getenv("API_TTS_MODEL", "gpt-4o-mini-tts"),
        "voice": os.getenv("API_TTS_VOICE", "nova"),
        "instructions": os.getenv(
            "API_TTS_INSTRUCTIONS",
            "Hablá en español rioplatense, con tono cálido y natural. "
            "Hablá rápido, con ritmo enérgico y sin pausas largas entre frases.",
        ),
        "speed": float(os.getenv("API_TTS_SPEED", "1.25")),
    }

    agent = {
        "recursion_limit": int(os.getenv("AGENT_RECURSION_LIMIT", "10")),
    }

    redis = {
        "url": os.getenv("REDIS_URL", ""),
    }

    mongo = {
        "url": os.getenv("MONGO_URL", ""),
        "db": os.getenv("MONGO_DB", "consus_ai"),
    }

    langfuse = {
        "secret_key": os.getenv("LANGFUSE_SECRET_KEY", ""),
        "public_key": os.getenv("LANGFUSE_PUBLIC_KEY", ""),
        "host": os.getenv("LANGFUSE_BASE_URL", "") or os.getenv("LANGFUSE_HOST", ""),
    }

    @classmethod
    def enabled_mcp_servers(cls) -> dict[str, dict]:
        return {name: cfg for name, cfg in cls.mcp.items() if cfg["url"]}


config = Config()

divider()
for _name, _cfg in config.mcp.items():
    if _cfg["url"]:
        _auth = "+auth" if _cfg["headers"] else "sin auth"
        print(f"MCP {_name}: {_cfg['url']} ({_auth})")
    else:
        print(f"MCP {_name}: (deshabilitado)")
print("MCP timeout:", config.mcp_timeout)
print("Finance config (tools locales):", config.finance["base_url"], "- mock:", config.finance["mock"])
print("Redis URL:", config.redis["url"])
print("Mongo URL:", (config.mongo["url"][:24] + "...") if config.mongo["url"] else "(disabled)", "- DB:", config.mongo["db"])
divider()
print("OpenAI config:", config.openai_api_key[:6] + "...")
print("OpenAI model:", config.openai_model)
print("API key:", config.api["key"][:6] + "...")
print("API host:", config.api["host"])
print("API port:", config.api["port"])
print("API base path:", config.api["base_path"])
print("Agent recursion limit:", config.agent["recursion_limit"])
print("Langfuse host:", config.langfuse["host"] or "(disabled)")
divider()
