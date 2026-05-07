import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from rich.console import Console
from rich.markdown import Markdown
from core.config import config
from stockear.tools import StockearToolkit
from stockear.service import StockearService

logger = logging.getLogger("stockear-ai")
console = Console()

async def validate_service_status():
    console.print("Validando servicio de stockear...")
    response = await StockearService(base_url=config.stockear['base_url'], api_key=config.stockear['api_key']).health_check();

    if(response):
        console.print("[green]Stockear service is available[/green]")
    else:
        console.print(f"[bold red]ERROR:[/bold red] Stockear service is not available {response}")


async def stockear_agent():
    await validate_service_status()
    llm = ChatOpenAI(model=config.openai_model, api_key=config.openai_api_key, temperature=0, streaming=True, model_kwargs={"stream_options": {"include_usage": True}})
    agent = create_agent(
        model=llm, 
        tools=StockearToolkit().get_tools(), 
        system_prompt="""Eres un asistente que ayuda a gestionar el stock de productos. Usa las herramientas cuando sea necesario.
            PASOS
            - Para modificar cantidades del stock, primero tenes que buscar el product_id usando la herramienta list_stock_products y el input proporcionado por el usuario.

            RESPUESTAS
            - Las respuestas finales deberan ser cortas pero no omitas informacion relevante. No uses frases innecesarias para continuar la conversacion.
            - Cuando tenes que contestar sobre la cantidad actual de stock, responde siempre con unidades. No uses litros, kilos, etc.
            - Usa _id (no productId) para referirte al ID del stock de un producto en particular.
            - En caso de que al tratar de modificar un stock, haya dos productos que coincidan con el input del usuario, NO ASUMAS A CUAL HACE REFERENCIA, preguntale  explicitamente a que producto se refiere.
            - No le muestres IDs al usuario a menos que te lo pida explicitamente.
            - Hazle preguntas al usuario solamente cuando sea necesario, pero no excluyas preguntas importantes.
        """,
        name="stockear",
        checkpointer=InMemorySaver()
    )

    return agent

# async def main():
#     log_path = Path(__file__).resolve().parents[2] / "logs" / "stockear.log"
#     log_path.parent.mkdir(parents=True, exist_ok=True)
#     logging.basicConfig(
#         level=logging.INFO,
#         format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
#         handlers=[logging.FileHandler(log_path, mode="a", encoding="utf-8")],
#     )

#     agent = await stockear_agent()
#     run_config = {"configurable": {"thread_id": "1"}}

#     console.print("[bold cyan]Stockear agent listo.[/bold cyan]")
#     console.print("Escribí tu consulta (o 'salir' para terminar).")

#     while True:
#         try:
#             user_input = console.input("[bold magenta]> [/bold magenta]").strip()
#         except (EOFError, KeyboardInterrupt):
#             console.print()
#             break

#         if not user_input:
#             continue
#         if user_input.lower() in {"salir", "exit", "quit"}:
#             break

#         final_message = None
#         async for update in agent.astream(
#             {"messages": [{"role": "user", "content": user_input}]},
#             run_config,
#             stream_mode="updates",
#         ):
#             for node, payload in update.items():
#                 messages = payload.get("messages", []) if isinstance(payload, dict) else []
#                 for msg in messages:
#                     final_message = msg
#                     for tc in getattr(msg, "tool_calls", None) or []:
#                         logger.info("[%s] tool_call → %s(%s)", node, tc.get("name"), tc.get("args"))
#                     tool_name = getattr(msg, "name", None)
#                     content = getattr(msg, "content", "")
#                     if tool_name and content:
#                         logger.info("[%s] tool_result %s → %s", node, tool_name, content)
#                     elif content and not getattr(msg, "tool_calls", None):
#                         logger.info("[%s] assistant → %s", node, content)

#         if final_message is not None:
#             content = getattr(final_message, "content", "")
#             if content:
#                 console.print(Markdown(content))

# if __name__ == "__main__":
#     import asyncio
#     asyncio.run(main())