"""Voice-mode CLI entry for consus-ai.

This is the integration layer: wires the portable `voice/` module to the
consus-ai supervisor and Langfuse tracing. If you want to use voice with a
different backend, write your own main and provide a different `command_handler`.
"""
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sounddevice as sd
from rich.console import Console
from rich.markdown import Markdown

from core.langfuse_client import startup_check as langfuse_startup_check
from supervisor.agent import supervisor_agent
from core.supervisor_run import run_supervisor
from voice.assistant import VoiceAssistant
from voice.config import VoiceConfig

logger = logging.getLogger("consus-ai")
console = Console()


def _on_status_change(status: str) -> None:
    console.print(f"[dim]{status}[/dim]")


def _on_transcript(role: str, text: str) -> None:
    if role == "user":
        console.print(f"[bold magenta]> [/bold magenta]{text}")
    elif role == "assistant" and text:
        console.print(Markdown(text))


def _setup_logging() -> None:
    log_path = Path(__file__).resolve().parents[1] / "logs" / "consus.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_path, mode="a", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def _log_active_mic(console: Console) -> None:
    try:
        devices = sd.query_devices()
        default_in = sd.default.device[0]
        if default_in is None:
            console.print("[yellow]mic: no default input device found[/yellow]")
            return
        name = devices[default_in]["name"]
        channels = devices[default_in]["max_input_channels"]
        sample_rate = int(devices[default_in]["default_samplerate"])
        console.print(
            f"[bold green]mic:[/bold green] [{default_in}] {name} "
            f"[dim]({channels}ch · {sample_rate} Hz)[/dim]"
        )
        logger.info("active microphone: [%d] %s (%dch, %d Hz)", default_in, name, channels, sample_rate)
    except Exception as e:
        console.print(f"[red]mic: could not query audio devices — {e}[/red]")
        logger.error("could not query audio devices: %s", e)


async def _build_supervisor():
    return await supervisor_agent(response_mode="voice")


def main() -> None:
    _setup_logging()

    langfuse_status = langfuse_startup_check()
    console.print(f"Langfuse: {langfuse_status}")

    bootstrap_loop = asyncio.new_event_loop()
    try:
        supervisor = bootstrap_loop.run_until_complete(_build_supervisor())
    finally:
        bootstrap_loop.close()

    async def command_handler(user_input: str) -> str:
        _, text = await run_supervisor(
            supervisor, user_input, "voice", trace_name="voice-chat"
        )
        return text

    cfg = VoiceConfig.from_env()
    assistant = VoiceAssistant(
        cfg=cfg,
        command_handler=command_handler,
        on_status_change=_on_status_change,
        on_transcript=_on_transcript,
    )

    _log_active_mic(console)
    console.print("[bold cyan]Consus voice listo.[/bold cyan]")
    console.print(f"Decí '[yellow]{assistant.wake_word}[/yellow]' seguido de tu consulta. Ctrl+C para salir.")
    assistant.run()


if __name__ == "__main__":
    main()
