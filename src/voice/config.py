"""Configuration for the voice module.

Build a `VoiceConfig` and pass it to `VoiceAssistant`. The app owns where these
values come from — env vars, a settings file, hard-coded, etc. `from_env()` is
provided as a convenience for the consus-ai env layout, but other apps can
construct VoiceConfig directly.
"""
import os
from dataclasses import dataclass, field


@dataclass
class VoiceConfig:
    """All settings the voice module reads. App constructs and injects."""

    # Identity
    assistant_name: str = "jarvis"
    language: str = "es"

    # OpenAI (used by Whisper API STT and OpenAI TTS provider)
    openai_api_key: str = ""
    # Biasing prompt sent to Whisper (~224 tokens max). If blank, voice supplies a generic
    # Spanish default that includes the assistant_name.
    whisper_prompt: str = ""

    # Wake-word detection
    wake_word_engine: str = "whisper"  # "whisper" (fuzzy-match) | "porcupine"
    wake_word_variants: tuple[str, ...] = field(default_factory=tuple)
    porcupine_access_key: str = ""
    porcupine_keyword_path: str = ""
    porcupine_sensitivity: float = 0.5

    # STT (final command transcription)
    stt_provider: str = "openai"  # "openai" (Whisper API) | "local"
    wake_word_provider: str = "openai"  # "openai" | "local" (pre-filter when whisper engine)
    whisper_local_model: str = "tiny"  # tiny | base | small (only when local STT is on)

    # TTS
    tts_provider: str = "kokoro"  # "traditional"|"pyttsx3"|"ai"|"openai"|"kokoro"
    tts_voice: str = ""  # blank/"default" = provider's built-in default voice

    # VAD
    vad_engine: str = "silero"  # "silero" | "cobra" | "energy"
    silero_voice_prob_threshold: float = 0.3
    cobra_voice_prob_threshold: float = 0.5

    @classmethod
    def from_env(cls) -> "VoiceConfig":
        """Build a VoiceConfig from environment variables (consus-ai layout)."""
        return cls(
            assistant_name=os.getenv("ASSISTANT_NAME", "jarvis"),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            whisper_prompt=os.getenv("WHISPER_PROMPT", ""),
            wake_word_engine=os.getenv("WAKE_WORD_ENGINE", "whisper").lower(),
            wake_word_variants=tuple(
                v.strip().lower()
                for v in os.getenv("WAKE_WORD_VARIANTS", "").split(",")
                if v.strip()
            ),
            porcupine_access_key=os.getenv("PORCUPINE_ACCESS_KEY", ""),
            porcupine_keyword_path=os.getenv(
                "PORCUPINE_KEYWORD_PATH", "assets/wake_words/consus.ppn"
            ),
            porcupine_sensitivity=float(os.getenv("PORCUPINE_SENSITIVITY", "0.5")),
            stt_provider=os.getenv("STT_PROVIDER", "openai").lower(),
            wake_word_provider=os.getenv("WAKE_WORD_PROVIDER", "openai").lower(),
            whisper_local_model=os.getenv("WHISPER_LOCAL_MODEL", "tiny"),
            tts_provider=os.getenv("TTS_PROVIDER", "kokoro").lower(),
            tts_voice=os.getenv("TTS_VOICE", ""),
            vad_engine=os.getenv("VAD_ENGINE", "silero").lower(),
            silero_voice_prob_threshold=float(
                os.getenv("SILERO_VOICE_PROB_THRESHOLD", "0.3")
            ),
            cobra_voice_prob_threshold=float(
                os.getenv("COBRA_VOICE_PROB_THRESHOLD", "0.5")
            ),
        )

    def default_whisper_prompt(self) -> str:
        """Generic Spanish prompt used when `whisper_prompt` is blank."""
        return (
            f"Hola {self.assistant_name}. Asistente personal en español "
            "(voseo argentino: prendé, andá, mostrame, traé)."
        )

    def resolved_whisper_prompt(self) -> str:
        return self.whisper_prompt or self.default_whisper_prompt()
