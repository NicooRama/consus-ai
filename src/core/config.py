"""Application settings, loaded from environment variables / .env."""
from dotenv import load_dotenv
import os
load_dotenv()

def divider():
    print("="*100)

class Config:
    assistant_name: str = os.getenv("ASSISTANT_NAME", "consus")
    wake_word_variants: tuple = tuple(
        v.strip().lower()
        for v in os.getenv("WAKE_WORD_VARIANTS", "").split(",")
        if v.strip()
    )
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    stockear = {
        "base_url": os.getenv("STOCKEAR_API_BASE_URL", ""),
        "api_key": os.getenv("STOCKEAR_API_KEY", ""),
    }
    poke_collection = {
        "base_url": os.getenv("POKE_COLLECTION_API_BASE_URL", ""),
        "api_key": os.getenv("POKE_COLLECTION_API_KEY", ""),
    }
    finance = {
        "base_url": os.getenv("FINANCE_API_BASE_URL", ""),
        "api_key": os.getenv("FINANCE_API_KEY", ""),
        "mock": os.getenv("FINANCE_MOCK", "false").lower() == "true",
    }
    power_sandwiches = {
        "base_url": os.getenv("POWER_SANDWICHES_API_BASE_URL", ""),
        "api_key": "",
    }
    langchain = {
        "tracing": os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true",
        "api_key": os.getenv("LANGCHAIN_API_KEY", ""),
        "project": os.getenv("LANGCHAIN_PROJECT", "consus-ai"),
    }

    stt = {
        # Final command transcription engine: "openai" (Whisper API) | "local" (local whisper).
        # "whisper" kept as a backwards-compatible alias for "openai".
        "provider": os.getenv("STT_PROVIDER", "openai"),
        # Wake-word pre-filter engine: "openai" | "local". Ignored when provider="local".
        "wake_word_provider": os.getenv("WAKE_WORD_PROVIDER", "openai"),
        "local_model": os.getenv("WHISPER_LOCAL_MODEL", "tiny"),
    }

    tts = {
        "provider": os.getenv("TTS_PROVIDER", "pyttsx3"),
        "voice": os.getenv("TTS_VOICE", "default"),
    }

    api = {
        "key": os.getenv("API_KEY", ""),
        "host": os.getenv("API_HOST", "127.0.0.1"),
        "port": int(os.getenv("API_PORT", "8000")),
        # Base path the API is mounted under when behind a reverse proxy
        # (e.g. nginx routes `/consus/...` to this service). Empty for direct dev runs.
        "base_path": os.getenv("API_BASE_PATH", "").rstrip("/"),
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

    poke_collection_cache = {
        "ttl": int(os.getenv("POKE_COLLECTION_CACHE_TTL", "300")),
    }

    langfuse = {
        "secret_key": os.getenv("LANGFUSE_SECRET_KEY", ""),
        "public_key": os.getenv("LANGFUSE_PUBLIC_KEY", ""),
        "host": os.getenv("LANGFUSE_BASE_URL", "") or os.getenv("LANGFUSE_HOST", ""),
    }

config = Config()

divider()
print("Stockear config:", config.stockear["base_url"], "-", config.stockear["api_key"][:6] + "...")
print("Poke-collection config:", config.poke_collection["base_url"], "-", config.poke_collection["api_key"][:6] + "...", "- cache TTL:", config.poke_collection_cache["ttl"])
print("Finance config:", config.finance["base_url"], "-", config.finance["api_key"][:6] + "...", "- mock:", config.finance["mock"])
print("Power-sandwiches config:", config.power_sandwiches["base_url"])
print("Redis URL:", config.redis["url"])
print("Mongo URL:", (config.mongo["url"][:24] + "...") if config.mongo["url"] else "(disabled)", "- DB:", config.mongo["db"])
divider()
print("OpenAI config:", config.openai_api_key[:6] + "...")
print("Assistant name:", config.assistant_name)
print("Wake word variants:", config.wake_word_variants)
print("OpenAI model:", config.openai_model)
print("STT provider:", config.stt["provider"])
print("Wake-word provider:", config.stt["wake_word_provider"])
print("Local model:", config.stt["local_model"])
print("TTS provider:", config.tts["provider"])
print("TTS voice:", config.tts["voice"])
print("API key:", config.api["key"][:6] + "...")
print("API host:", config.api["host"])
print("API port:", config.api["port"])
print("API base path:", config.api["base_path"])
print("Agent recursion limit:", config.agent["recursion_limit"])
print("Langfuse host:", config.langfuse["host"] or "(disabled)")
divider()