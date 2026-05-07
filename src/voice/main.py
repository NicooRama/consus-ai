import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rich.console import Console
from rich.markdown import Markdown

from supervisor.agent import supervisor_agent
from voice.assistant import VoiceAssistant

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
    log_path = Path(__file__).resolve().parents[2] / "logs" / "consus.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_path, mode="a", encoding="utf-8")],
    )


async def _build_supervisor():
    return await supervisor_agent(response_mode="voice")


def main() -> None:
    _setup_logging()

    bootstrap_loop = asyncio.new_event_loop()
    try:
        supervisor = bootstrap_loop.run_until_complete(_build_supervisor())
    finally:
        bootstrap_loop.close()

    assistant = VoiceAssistant(
        supervisor=supervisor,
        on_status_change=_on_status_change,
        on_transcript=_on_transcript,
    )

    console.print("[bold cyan]Consus voice listo.[/bold cyan]")
    console.print(f"Decí '[yellow]{assistant.wake_word}[/yellow]' seguido de tu consulta. Ctrl+C para salir.")
    assistant.run()


if __name__ == "__main__":
    main()
