"""Application settings, loaded from environment variables / .env."""
from dotenv import load_dotenv
import os
load_dotenv()

class Config:
    assistant_name: str = os.getenv("ASSISTANT_NAME", "consus")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    stockear = {
        "base_url": os.getenv("STOCKEAR_API_BASE_URL", ""),
        "api_key": os.getenv("STOCKEAR_API_KEY", ""),
    }
    langchain = {
        "tracing": os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true",
        "api_key": os.getenv("LANGCHAIN_API_KEY", ""),
        "project": os.getenv("LANGCHAIN_PROJECT", "consus-ai"),
    }

    stt = {
        "provider": os.getenv("STT_PROVIDER", "whisper"),
    }

    tts = {
        "provider": os.getenv("TTS_PROVIDER", "pyttsx3"),
        "voice": os.getenv("TTS_VOICE", "default"),
    }

config = Config()

print("====================================")
print(config.stockear)
print("====================================")