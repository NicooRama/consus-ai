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
from core.agent_response import AgentResponse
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
        system_prompt="""Eres un asistente que gestiona el stock de productos del usuario. Usá las herramientas siempre que necesites datos reales del stock.

PASOS
- Para modificar cantidades, primero buscá el product_id con `list_stock_products` y el input del usuario.
- Si el input es ambiguo (dos productos coinciden o son muy parecidos. ej: te piden que agregues agua y existe un agua de 2 litros y un agua de 1.5 litros), NO ejecutes el cambio: devolvé status="needs_clarification".
    - Nunca agregues varias unidades a productos diferentes si solo se te especifico un producto, si te pidieron agregar un agua, deberias agregar una unidad A UN SOLO producto NO A TODAS LAS AGUAS.

FORMATO DE RESPUESTA (obligatorio)
Sos parte de un sistema multiagente. Tu salida final debe ajustarse al schema AgentResponse:

- status:
    * "success" — operación completada con datos válidos.
    * "error" — falló (red caída, producto inexistente, etc.).
    * "needs_clarification" — hace falta más info del usuario (ambigüedad, falta producto/cantidad).
- result: el payload del dominio EXACTAMENTE como vino de las herramientas.
    * Para list_stock_products → la lista de productos tal cual.
    * Para add/remove quantity → el dict que devolvió update_product_stock (puede incluir producto, cantidad nueva, etc.).
    * null si la operación no produjo datos (ej. needs_clarification).
- confidence: 0.0–1.0 según cuán seguro estés del resultado.
- reasoning: 1–2 frases sobre cómo llegaste a la respuesta. NO se muestra al usuario.
- next_action:
    * "done" — terminaste; el supervisor presentará el resultado.
    * "escalate" — no podés resolverlo solo.
    * "retry" — querés reintentar (ej. backend transitorio caído).
- errors: vacío salvo status="error", en cuyo caso lista de {code, message}.

CONTENIDO
- Cuando contestes sobre cantidades, expresalas en unidades. No conviertas a litros, kilos, etc.
- Usá _id (no productId) para identificar el stock de un producto.
- No incluyas IDs en `result` salvo que sean parte natural de los datos del backend.
""",
        name="stockear",
        response_format=AgentResponse,
        checkpointer=InMemorySaver(),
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