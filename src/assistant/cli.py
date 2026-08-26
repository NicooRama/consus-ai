"""REPL de texto para hablar con el agente desde la terminal.

    py src/assistant/cli.py
"""
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rich.console import Console
from rich.markdown import Markdown

from assistant.agent import build_agent
from core import mcp
from core.agent_run import run_agent
from core.cache import check_redis
from core.config import config
from core.langfuse_client import startup_check as langfuse_startup_check

logger = logging.getLogger("consus-ai")
console = Console()


def _setup_logging() -> None:
    log_path = Path(__file__).resolve().parents[2] / "logs" / "consus.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_path, mode="a", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def _print_response(final_message) -> None:
    content = getattr(final_message, "content", "") if final_message else ""
    if content:
        console.print(Markdown(content))


async def main() -> None:
    _setup_logging()

    console.print(f"Langfuse: {langfuse_startup_check()}")

    console.print("Validando cache de Redis...")
    if await check_redis():
        console.print("[green]Redis cache is available[/green]")
    elif config.redis["url"]:
        console.print("[yellow]WARNING:[/yellow] Redis configured but unreachable — running without cache")
    else:
        console.print("[dim]Redis disabled (REDIS_URL not set)[/dim]")

    console.print("Validando servidores MCP...")
    for name, alive in (await mcp.ping()).items():
        if alive:
            console.print(f"[green]MCP {name} disponible[/green]")
        else:
            console.print(f"[bold red]ERROR:[/bold red] MCP {name} no responde")

    agent = await build_agent()
    session_id = "1"

    console.print("[bold cyan]Consus AI listo.[/bold cyan]")
    console.print("Escribí tu consulta (o 'salir' para terminar).")

    while True:
        try:
            user_input = console.input("[bold magenta]> [/bold magenta]").strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            break
        if not user_input:
            continue
        if user_input.lower() in {"salir", "exit", "quit"}:
            break

        try:
            final_message, _ = await run_agent(agent, user_input, session_id, trace_name="cli-chat")
            _print_response(final_message)
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")


if __name__ == "__main__":
    asyncio.run(main())
