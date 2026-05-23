import asyncio
import inspect
import logging
import threading
import time
from typing import Any, Awaitable, Callable, Optional, Union

from voice.config import VoiceConfig
from voice.speech import WakeWordDetector
from voice.tts import build_tts

logger = logging.getLogger("consus-ai")

CommandHandler = Union[
    Callable[[str], Awaitable[str]],
    Callable[[str], str],
]


class VoiceAssistant:
    """Voice frontend: wake-word → STT → user-provided command_handler → TTS.

    `command_handler` is any callable (sync or async) that takes the transcribed user
    command (str) and returns the assistant's reply (str). The voice module doesn't
    know what runs behind it — LLM, rules engine, anything.
    """

    COOLDOWN_SECONDS = 1.0

    def __init__(
        self,
        cfg: VoiceConfig,
        command_handler: CommandHandler,
        on_status_change: Optional[Callable[[str], None]] = None,
        on_transcript: Optional[Callable[[str, str], None]] = None,
    ):
        self.cfg = cfg
        self._command_handler = command_handler
        self.wake_word = cfg.assistant_name.lower()

        self.tts = build_tts(
            provider=cfg.tts_provider,
            voice=cfg.tts_voice,
            api_key=cfg.openai_api_key,
        )
        self.wake_detector = WakeWordDetector(cfg=cfg)

        self._on_status_change = on_status_change
        self._on_transcript = on_transcript
        self._running = False
        self._is_processing = False
        self._last_response_time: float = 0.0
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def _update_status(self, status: str) -> None:
        logger.info("status: %s", status)
        if self._on_status_change:
            try:
                self._on_status_change(status)
            except Exception as e:
                logger.warning("status callback error: %s", e)

    def _add_transcript(self, role: str, text: str) -> None:
        if self._on_transcript:
            try:
                self._on_transcript(role, text)
            except Exception as e:
                logger.warning("transcript callback error: %s", e)

    def start(self) -> None:
        self._running = True
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self.wake_detector.start(self._on_wake_word)
        self._update_status(f"Escuchando... Decí '{self.wake_word}' para activar")
        logger.info("voice assistant started")

    def stop(self) -> None:
        self._running = False
        self.wake_detector.stop()
        if self._loop:
            self._loop.close()
            self._loop = None
        self._update_status("Detenido")
        logger.info("voice assistant stopped")

    def run(self) -> None:
        """Blocking entry point: start, listen forever, stop on KeyboardInterrupt."""
        self.start()
        try:
            while self._running:
                self.listen_cycle()
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def listen_cycle(self) -> None:
        if not self._running or self._is_processing:
            time.sleep(0.05)
            return
        if time.time() - self._last_response_time < self.COOLDOWN_SECONDS:
            time.sleep(0.05)
            return

        try:
            result = self.wake_detector.listen_once()
        except Exception as e:
            logger.error("error in listen cycle: %s", e)
            self._update_status(f"Error: {str(e)[:50]}")
            return

        if self._is_processing:
            logger.debug("discarding audio captured during processing")
            return
        if time.time() - self._last_response_time < self.COOLDOWN_SECONDS:
            logger.debug("cooldown — discarding audio")
            return

        if result:
            self._is_processing = True
            threading.Thread(target=self._process_command, args=(result,), daemon=True).start()

    def _on_wake_word(self, command: str) -> None:
        # Hook for callers that want to inject a command directly.
        if not self._is_processing:
            self._is_processing = True
            threading.Thread(target=self._process_command, args=(command,), daemon=True).start()

    def process_text_input(self, command: str) -> None:
        """Process a text command (useful for tests / GUI input)."""
        if not command.strip():
            return
        self._is_processing = True
        threading.Thread(target=self._process_command, args=(command,), daemon=True).start()

    def _process_command(self, command: str) -> None:
        self._update_status("Procesando...")
        self.tts.speak("Procesando")
        self._add_transcript("user", command)

        try:
            response = self._invoke_handler(command)
            response = response or "No pude generar una respuesta."
            self._add_transcript("assistant", response)
            self._update_status("Hablando...")
            self.tts.speak(response)
        except Exception as e:
            logger.error("error processing command: %s", e)
            error_msg = "Lo siento, hubo un error procesando tu solicitud."
            self._add_transcript("assistant", error_msg)
            try:
                self.tts.speak(error_msg)
            except Exception as tts_err:
                logger.warning("TTS error on fallback: %s", tts_err)
        finally:
            self._last_response_time = time.time()
            self._update_status(f"Escuchando... Decí '{self.wake_word}' para activar")
            self._is_processing = False

    def _invoke_handler(self, user_input: str) -> str:
        result: Any = self._command_handler(user_input)
        if inspect.isawaitable(result):
            assert self._loop is not None, "VoiceAssistant.start() must run before async handlers"
            return self._loop.run_until_complete(result)  # type: ignore[arg-type]
        return result
