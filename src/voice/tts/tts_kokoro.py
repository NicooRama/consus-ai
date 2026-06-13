import logging
import os
import wave
from pathlib import Path

import numpy as np

# Must be set before misaki/kokoro import so the espeak-ng C library finds its data
# even when the compiled-in default path (e.g. a CI build dir) doesn't exist at runtime.
try:
    import espeakng_loader
    _data = espeakng_loader.get_data_path()
    # C library reads ESPEAK_DATA_PATH; phonemizer Python reads PHONEMIZER_ESPEAK_DATA_PATH
    os.environ.setdefault("ESPEAK_DATA_PATH", _data)
    os.environ.setdefault("PHONEMIZER_ESPEAK_DATA_PATH", _data)
    os.environ.setdefault("PHONEMIZER_ESPEAK_LIBRARY", espeakng_loader.get_library_path())
    espeakng_loader.make_library_available()
except Exception:
    pass

from voice.core.audio_player import AudioPlayer
from voice.tts.base import TTSProvider

logger = logging.getLogger("consus-ai")

SAMPLERATE = 24000

# Pre-rendered canned responses. Slugs become filenames under CACHE_DIR; the value is the
# exact text that callers pass to .speak() — match must be byte-for-byte for a cache hit.
# Build the WAVs with `python scripts/build_audio_cache.py` after editing this dict.
CACHE_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio_cache"
PHRASES: dict[str, str] = {
    "procesando": "Procesando",
    "lo_siento_error": "Lo siento, hubo un error procesando tu solicitud.",
    "no_pude_generar": "No pude generar una respuesta.",
    "listo": "Listo",
    "escuchando": "Escuchando",
    "no_entendi": "No te entendí.",
    "no_puedo_ayudarte": "No puedo ayudarte con eso.",
}


def _load_wav_float32(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wav:
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
    return pcm.astype(np.float32) / 32768.0


class KokoroTextToSpeech(TTSProvider):
    """Local TTS using Kokoro-82M (offline, no API key required).

    Pre-rendered clips for phrases listed in `PHRASES` (built by scripts/build_audio_cache.py)
    are loaded into memory at init and played instantly without re-synthesising.
    """

    name = "kokoro"
    default_voice = "em_alex"
    DEFAULT_LANG = "e"  # kokoro language code: 'e' = Spanish, 'a' = American English, ...

    def __init__(
        self,
        voice: str = "em_alex",
        lang_code: str = DEFAULT_LANG,
        speed: float = 1.0,
    ):
        from kokoro import KPipeline

        self.voice = voice
        self.lang_code = lang_code
        self.speed = speed
        self._pipeline = KPipeline(lang_code=lang_code)
        self._cache = self._load_cache()
        logger.info(
            "Kokoro TTS initialized: lang=%s, voice=%s, cached=%d/%d",
            lang_code, voice, len(self._cache), len(PHRASES),
        )

    def _load_cache(self) -> dict[str, np.ndarray]:
        cache: dict[str, np.ndarray] = {}
        for slug, text in PHRASES.items():
            path = CACHE_DIR / f"{slug}.wav"
            if path.exists():
                cache[text] = _load_wav_float32(path)
        return cache

    def synthesize(self, text: str) -> np.ndarray:
        """Return float32 mono PCM audio at SAMPLERATE. Empty array if nothing was produced."""
        if not text:
            return np.array([], dtype=np.float32)
        chunks: list[np.ndarray] = []
        for _, _, audio in self._pipeline(text, voice=self.voice, speed=self.speed):
            chunks.append(np.asarray(audio, dtype=np.float32))
        if not chunks:
            return np.array([], dtype=np.float32)
        return np.concatenate(chunks)

    def speak(self, text: str) -> None:
        if not text:
            return
        cached = self._cache.get(text)
        if cached is not None:
            logger.info("Kokoro TTS (cached): %s", text[:50])
            AudioPlayer.play(cached, samplerate=SAMPLERATE)
            return
        logger.info("Kokoro TTS speaking: %s...", text[:50])
        samples = self.synthesize(text)
        if samples.size == 0:
            return
        AudioPlayer.play(samples, samplerate=SAMPLERATE)
