import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph_supervisor import create_supervisor
from rich.console import Console
from rich.markdown import Markdown

from core.config import config
from stockear.agent import stockear_agent

logger = logging.getLogger("consus-ai")
console = Console()


modes = {
    "markdown": "Responde usando markdown",
    "voice": """
Tu respuesta va a ser leida por un agente de TTS, por lo tanto responde sin usar markdown ni caracteres especiales como asteriscos o guiones, tampoco enumneraciones.
Por ejemplo, si tenes que listar los productos del stock del usuario, deberias contestar similar a esto:
"Tienes 1 unidad de agua mineral villa del sur de 2.25L y dos unidades de terma pomelo"
"""
}

async def supervisor_agent(response_mode="markdown"):
    llm = ChatOpenAI(model=config.openai_model, api_key=config.openai_api_key, temperature=0)

    sub_agents = [
        await stockear_agent(),
        # await ventas_agent(),
        # await compras_agent(),
    ]

    prompt = f"""Eres el supervisor de un equipo de agentes especializados.
Cada solicitud del usuario debe enrutarse al agente más adecuado.

AGENTES DISPONIBLES
- stockear: gestiona el stock de productos (consultar, agregar, remover cantidades).
    - Si un usuario te pregunta acerca de cantidades de productos (como agua, cafe, servilletas, etc.), delega a este agente.

REGLAS
- Delega siempre que la solicitud caiga dentro del dominio de un agente.
- No menciones a los agentes ni la delegación al usuario.
- Responde tú mismo solo si ningún agente aplica.

{modes[response_mode]}
"""
    
    workflow = create_supervisor(
        agents=sub_agents,
        model=llm,
        prompt=prompt,
        name="supervisor",
    )

    return workflow.compile(checkpointer=InMemorySaver())


def print_response(final_message):
    if final_message is not None:
        content = getattr(final_message, "content", "")
        if content:
            console.print(Markdown(content))

async def log_reasoning(agent, user_input, run_config):
    final_message = None
    async for update in agent.astream(
        {"messages": [{"role": "user", "content": user_input}]},
        run_config,
        stream_mode="updates",
    ):
        for node, payload in update.items():
            messages = payload.get("messages", []) if isinstance(payload, dict) else []
            for msg in messages:
                final_message = msg
                for tc in getattr(msg, "tool_calls", None) or []:
                    logger.info("[%s] tool_call → %s(%s)", node, tc.get("name"), tc.get("args"))
                tool_name = getattr(msg, "name", None)
                content = getattr(msg, "content", "")
                if tool_name and content:
                    logger.info("[%s] tool_result %s → %s", node, tool_name, content)
                elif content and not getattr(msg, "tool_calls", None):
                    logger.info("[%s] assistant → %s", node, content)
    return final_message

async def main():
    log_path = Path(__file__).resolve().parents[2] / "logs" / "consus.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_path, mode="a", encoding="utf-8")],
    )

    agent = await supervisor_agent(response_mode="markdown")
    run_config = {"configurable": {"thread_id": "1"}}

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

        response_message = await log_reasoning(agent, user_input, run_config)
        print_response(response_message)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
