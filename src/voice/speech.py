import io
import logging
import re
from difflib import SequenceMatcher
from typing import Callable, Literal, Optional

import sounddevice as sd
import speech_recognition as sr
from openai import OpenAI

from core.config import config
from voice.audio import calibrate_threshold, record_phrase
from voice.tts import AITextToSpeech, TraditionalTTS

logger = logging.getLogger("consus-ai")


class SpeechToText:
    """Captures audio with sounddevice and transcribes it via OpenAI Whisper API."""

    def __init__(self, language: str = "es"):
        self.language = language
        self._client: Optional[OpenAI] = None
        self.silence_threshold: int = 500

        self.list_microphones()
        self._adjust_for_ambient_noise()

    def _client_lazy(self) -> OpenAI:
        if self._client is None:
            if not config.openai_api_key:
                raise ValueError("OPENAI_API_KEY is required for Whisper API")
            self._client = OpenAI(api_key=config.openai_api_key)
        return self._client

    def _adjust_for_ambient_noise(self) -> None:
        logger.info("adjusting for ambient noise...")
        self.silence_threshold = calibrate_threshold(1.0)
        logger.info("ambient noise adjustment complete (threshold=%d)", self.silence_threshold)

    def list_microphones(self) -> dict:
        devices = sd.query_devices()
        try:
            default_in = sd.default.device[0]
        except Exception:
            default_in = None

        mics = {i: d["name"] for i, d in enumerate(devices) if d["max_input_channels"] > 0}
        logger.info("available microphones:")
        for i, name in mics.items():
            marker = " <-- active" if i == default_in else ""
            logger.info("  [%d] %s%s", i, name, marker)
        return mics

    def set_microphone(self, device_index: int) -> bool:
        try:
            sd.default.device = (device_index, sd.default.device[1])
            self._adjust_for_ambient_noise()
            logger.info("microphone set to device index: %d", device_index)
            return True
        except Exception as e:
            logger.error("error setting microphone: %s", e)
            return False

    def list_speakers(self) -> dict:
        devices = sd.query_devices()
        try:
            default_out = sd.default.device[1]
        except Exception:
            default_out = None

        speakers = {i: d["name"] for i, d in enumerate(devices) if d["max_output_channels"] > 0}
        logger.info("available output devices:")
        for i, name in speakers.items():
            marker = " <-- active" if i == default_out else ""
            logger.info("  [%d] %s%s", i, name, marker)
        return speakers

    def set_speaker(self, device_index: int) -> bool:
        try:
            sd.default.device = (sd.default.device[0], device_index)
            logger.info("speaker set to device index: %d", device_index)
            return True
        except Exception as e:
            logger.error("error setting speaker: %s", e)
            return False

    def listen(self) -> Optional[str]:
        """Block until a phrase is captured, then transcribe it. Returns None on no audio / error."""
        logger.info("listening for speech...")
        try:
            audio = record_phrase(self.silence_threshold)
        except Exception as e:
            logger.error("microphone error: %s", e)
            return None

        if audio is None:
            return None

        try:
            return self._transcribe(audio)
        except Exception as e:
            logger.error("STT error: %s", e)
            return None

    def _transcribe(self, audio: sr.AudioData) -> str:
        buf = io.BytesIO(audio.get_wav_data())
        buf.name = "audio.wav"
        response = self._client_lazy().audio.transcriptions.create(
            model="whisper-1",
            file=buf,
            language=self.language,
        )
        text = (response.text or "").strip()
        logger.info("recognized: %s", text)
        return text


class TextToSpeech:
    """TTS engine selector: traditional | ai."""

    def __init__(self, engine: Literal["traditional", "ai"] = "traditional", voice: str = "alloy"):
        self.engine = engine
        self._traditional = TraditionalTTS()
        self.ai_tts: Optional[AITextToSpeech] = None

        if engine == "ai":
            try:
                self.ai_tts = AITextToSpeech(voice=voice)
                logger.info("AI TTS enabled as primary")
            except Exception as e:
                logger.warning("failed to initialize AI TTS, falling back to traditional: %s", e)
                self.engine = "traditional"

    def speak(self, text: str) -> None:
        try:
            if self.engine == "ai" and self.ai_tts:
                self.ai_tts.speak(text)
            else:
                self._traditional.speak(text)
        except Exception as e:
            logger.error("TTS error: %s", e)
            if self.engine != "traditional":
                logger.info("falling back to traditional TTS")
                self._traditional.speak(text)


class WakeWordDetector:
    """Listens for a wake word and extracts the trailing command."""

    # Common Whisper Spanish mistranscriptions per wake word.
    BUILTIN_VARIANTS = {
        "consus": (
            "consus", "cónsul", "consul", "consuso", "concuso", "consultas", "censos",
        ),
        "jarvis": (
            "jarvis", "yarvis", "sharvis", "charvis", "jarbis", "yarbis", "harvis",
            "jarbi", "yarbi", "jarvi", "yarbí", "jarbí",
        ),
    }

    def __init__(
        self,
        wake_word: str = "consus",
        threshold: float = 0.65,
        variants: Optional[tuple[str, ...]] = None,
    ):
        self.wake_word = wake_word.lower()
        self.threshold = threshold
        if variants is not None:
            self.variants = tuple(v.lower() for v in variants)
        elif self.wake_word in self.BUILTIN_VARIANTS:
            self.variants = self.BUILTIN_VARIANTS[self.wake_word]
        else:
            self.variants = (self.wake_word,)
        self.stt = SpeechToText()
        self._running = False
        self._callback: Optional[Callable[[str], None]] = None

    def start(self, callback: Callable[[str], None]) -> None:
        self._callback = callback
        self._running = True
        logger.info("wake word detector started. Listening for '%s'...", self.wake_word)

    def stop(self) -> None:
        self._running = False
        logger.info("wake word detector stopped")

    def listen_once(self) -> Optional[str]:
        if not self._running:
            return None
        text = self.stt.listen()
        if not text:
            return None

        command = self._extract_command(text)
        if command is None:
            return None

        logger.info("wake word detected. Command: %r", command)
        if self._callback and command:
            self._callback(command)
        return command

    def _best_match(self, token: str) -> tuple[str, float]:
        best = ("", 0.0)
        for variant in self.variants:
            score = SequenceMatcher(None, token, variant).ratio()
            if score > best[1]:
                best = (variant, score)
        return best

    def _extract_command(self, transcript: str) -> Optional[str]:
        cleaned = re.sub(r"[^\w\s]", " ", transcript.lower(), flags=re.UNICODE).strip()
        tokens = cleaned.split()
        scored = [(i, t, *self._best_match(t)) for i, t in enumerate(tokens)]
        matches = [s for s in scored if s[3] >= self.threshold]

        if matches:
            i, token, variant, score = matches[0]
            logger.info("wake word matched: token=%r ~ %r (score=%.2f)", token, variant, score)
            return " ".join(tokens[i + 1:]).strip()

        if scored:
            top = sorted(scored, key=lambda s: s[3], reverse=True)[:3]
            logger.info(
                "wake word NOT matched (threshold=%.2f). top: %s",
                self.threshold,
                ", ".join(f"{t!r}~{v!r}={s:.2f}" for _, t, v, s in top),
            )
        return None
