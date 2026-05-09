"""Application settings, loaded from environment variables / .env."""
from dotenv import load_dotenv
import os
load_dotenv()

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
    }

    agent = {
        "recursion_limit": int(os.getenv("AGENT_RECURSION_LIMIT", "10")),
    }

    redis = {
        "url": os.getenv("REDIS_URL", ""),
    }

    poke_collection_cache = {
        "ttl": int(os.getenv("POKE_COLLECTION_CACHE_TTL", "300")),
    }

config = Config()

print("====================================")
print(config.stockear)
print("====================================")