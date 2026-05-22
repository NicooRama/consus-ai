import io
import logging
import re
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Callable, Literal, Optional

import numpy as np
import sounddevice as sd
import speech_recognition as sr
from openai import OpenAI

from core.config import config
from voice.audio import calibrate_threshold, record_phrase, record_phrase_vad
from voice.porcupine_wake import PorcupineWakeWord
from voice.tts import AITextToSpeech, KokoroTextToSpeech, TraditionalTTS

logger = logging.getLogger("consus-ai")


class SpeechToText:
    """Captures audio with sounddevice and transcribes via OpenAI Whisper API or local Whisper."""

    def __init__(self, language: str = "es"):
        self.language = language
        self._client: Optional[OpenAI] = None
        self._local_model: Optional[Any] = None
        self.silence_threshold: int = 500
        self.vad: Optional[Any] = None

        self.list_microphones()
        if config.vad_engine == "silero":
            from voice.silero import SileroVAD
            self.vad = SileroVAD(
                voice_prob_threshold=config.silero["voice_prob_threshold"],
            )
            logger.info("VAD: silero (skipping ambient-noise calibration)")
        elif config.vad_engine == "cobra":
            from voice.cobra_vad import CobraVAD
            self.vad = CobraVAD(
                access_key=config.porcupine["access_key"],
                voice_prob_threshold=config.cobra["voice_prob_threshold"],
            )
            logger.info("VAD: cobra (skipping ambient-noise calibration)")
        else:
            logger.info("VAD: energy (legacy)")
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

    def preload_local_model(self) -> None:
        """Eagerly load the local Whisper model (otherwise first call pays the cost)."""
        if self._local_model is not None:
            return
        import whisper as _whisper
        model_name = config.stt.get("local_model", "tiny")
        logger.info("loading local whisper model: %s ...", model_name)
        self._local_model = _whisper.load_model(model_name)
        logger.info("local whisper model ready")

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

    def capture(self) -> Optional[sr.AudioData]:
        """Block until a phrase is captured, then return the raw audio (no transcription)."""
        logger.info("listening for speech...")
        try:
            if self.vad is not None:
                return record_phrase_vad(self.vad)
            return record_phrase(self.silence_threshold)
        except Exception as e:
            logger.error("microphone error: %s", e)
            return None

    def close(self) -> None:
        if self.vad is not None:
            try:
                self.vad.cleanup()
            except Exception as e:
                logger.warning("VAD cleanup error: %s", e)
            self.vad = None

    def transcribe_api(self, audio: sr.AudioData) -> str:
        buf = io.BytesIO(audio.get_wav_data())
        buf.name = "audio.wav"
        response = self._client_lazy().audio.transcriptions.create(
            model="whisper-1",
            file=buf,
            language=self.language,
        )
        text = (response.text or "").strip()
        logger.info("api transcribed: %s", text)
        return text

    def transcribe_local(self, audio: sr.AudioData) -> str:
        self.preload_local_model()
        pcm_int16 = np.frombuffer(audio.get_raw_data(), dtype=np.int16)
        pcm_float32 = pcm_int16.astype(np.float32) / 32768.0
        result = self._local_model.transcribe(
            pcm_float32,
            language=self.language,
            fp16=False,
        )
        text = (result.get("text") or "").strip()
        logger.info("local transcribed: %s", text)
        return text

    def listen(self) -> Optional[str]:
        """Capture + transcribe via the API. Kept for backward compat / direct use."""
        audio = self.capture()
        if audio is None:
            return None
        try:
            return self.transcribe_api(audio)
        except Exception as e:
            logger.error("STT error: %s", e)
            return None


class TextToSpeech:
    """TTS engine selector: traditional | ai | kokoro."""

    def __init__(
        self,
        engine: Literal["traditional", "ai", "kokoro"] = "traditional",
        voice: str = "alloy",
    ):
        self.engine = engine
        self._traditional = TraditionalTTS()
        self.ai_tts: Optional[AITextToSpeech] = None
        self.kokoro_tts: Optional[KokoroTextToSpeech] = None

        if engine == "ai":
            try:
                self.ai_tts = AITextToSpeech(voice=voice)
                logger.info("AI TTS enabled as primary")
            except Exception as e:
                logger.warning("failed to initialize AI TTS, falling back to traditional: %s", e)
                self.engine = "traditional"
        elif engine == "kokoro":
            try:
                self.kokoro_tts = KokoroTextToSpeech(voice=voice)
                logger.info("Kokoro TTS enabled as primary")
            except Exception as e:
                logger.warning("failed to initialize Kokoro TTS, falling back to traditional: %s", e)
                self.engine = "traditional"

    def speak(self, text: str) -> None:
        try:
            if self.engine == "ai" and self.ai_tts:
                self.ai_tts.speak(text)
            elif self.engine == "kokoro" and self.kokoro_tts:
                self.kokoro_tts.speak(text)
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
        self.engine = config.wake_word_engine
        self.stt = SpeechToText()

        command_provider = config.stt.get("provider", "openai").lower()
        self.full_local = command_provider == "local"

        self.porcupine: Optional[PorcupineWakeWord] = None
        self.variants: tuple[str, ...] = (self.wake_word,)
        self.local_filter = False

        if self.engine == "porcupine":
            self.porcupine = PorcupineWakeWord(
                access_key=config.porcupine["access_key"],
                keyword_path=config.porcupine["keyword_path"],
                sensitivity=config.porcupine["sensitivity"],
            )
            if self.full_local:
                logger.info("STT mode: porcupine wake-word + local whisper (command)")
                self.stt.preload_local_model()
            else:
                logger.info("STT mode: porcupine wake-word + API whisper (command)")
        else:
            # legacy whisper-based wake-word detection
            if variants is not None:
                resolved = tuple(v.lower() for v in variants)
                source = "argument"
            elif config.wake_word_variants:
                resolved = config.wake_word_variants
                source = "env (WAKE_WORD_VARIANTS)"
            elif self.wake_word in self.BUILTIN_VARIANTS:
                resolved = self.BUILTIN_VARIANTS[self.wake_word]
                source = "built-in"
            else:
                resolved = (self.wake_word,)
                source = "wake-word only"

            if self.wake_word not in resolved:
                resolved = (self.wake_word,) + resolved
            self.variants = resolved
            logger.info("wake word variants (%s): %s", source, self.variants)

            self.local_filter = (
                self.full_local
                or config.stt.get("wake_word_provider", "openai").lower() == "local"
            )
            if self.full_local:
                logger.info("STT mode: full local (wake-word + command)")
            elif self.local_filter:
                logger.info("STT mode: local whisper (filter) + API (command)")
            else:
                logger.info("STT mode: API only")
            if self.local_filter:
                self.stt.preload_local_model()

        self._running = False
        self._callback: Optional[Callable[[str], None]] = None

    def start(self, callback: Callable[[str], None]) -> None:
        self._callback = callback
        self._running = True
        logger.info("wake word detector started. Listening for '%s'...", self.wake_word)

    def stop(self) -> None:
        self._running = False
        if self.porcupine is not None:
            self.porcupine.cleanup()
            self.porcupine = None
        self.stt.close()
        logger.info("wake word detector stopped")

    def listen_once(self) -> Optional[str]:
        if not self._running:
            return None
        if self.engine == "porcupine":
            return self._listen_once_porcupine()
        return self._listen_once_whisper()

    def _listen_once_porcupine(self) -> Optional[str]:
        assert self.porcupine is not None
        detected = self.porcupine.wait_for_wake_word(should_continue=lambda: self._running)
        if not detected:
            return None

        logger.info("recording command after wake word...")
        audio = self.stt.capture()
        if audio is None:
            logger.info("no command captured after wake word")
            return None

        try:
            text = (
                self.stt.transcribe_local(audio)
                if self.full_local
                else self.stt.transcribe_api(audio)
            )
        except Exception as e:
            logger.error("STT error: %s", e)
            return None

        command = (text or "").strip()
        if not command:
            return None

        logger.info("command: %r", command)
        self._save_debug_audio(audio, command)
        if self._callback:
            self._callback(command)
        return command

    def _listen_once_whisper(self) -> Optional[str]:
        audio = self.stt.capture()
        if audio is None:
            return None

        local_text: Optional[str] = None
        if self.local_filter:
            try:
                local_text = self.stt.transcribe_local(audio)
            except Exception as e:
                logger.error("local STT error: %s", e)
                return None
            if not local_text or self._extract_command(local_text) is None:
                return None  # wake word not present — discard

        if self.full_local:
            text = local_text or ""
        else:
            try:
                text = self.stt.transcribe_api(audio)
            except Exception as e:
                logger.error("API STT error: %s", e)
                return None

        if not text:
            return None
        command = self._extract_command(text)
        if command is None:
            return None

        logger.info("wake word detected. Command: %r", command)
        self._save_debug_audio(audio, command)
        if self._callback and command:
            self._callback(command)
        return command

    def _save_debug_audio(self, audio: sr.AudioData, command: str) -> None:
        try:
            import lameenc
            debug_dir = Path(__file__).resolve().parents[2] / "logs" / "voice_debug"
            debug_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            slug = re.sub(r"[^\w]+", "_", command.lower())[:40]
            path = debug_dir / f"{timestamp}_{slug}.mp3"
            encoder = lameenc.Encoder()
            encoder.set_bit_rate(128)
            encoder.set_in_sample_rate(audio.sample_rate)
            encoder.set_channels(1)
            encoder.set_quality(2)
            mp3_data = encoder.encode(audio.get_raw_data()) + encoder.flush()
            path.write_bytes(mp3_data)
            logger.info("debug audio saved: %s", path)
        except Exception as e:
            logger.warning("could not save debug audio: %s", e)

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
