import logging

from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from rich.console import Console

from core.config import config
from core.agent_response import AgentResponse
from core.langfuse_client import get_langfuse_handler
from core.usage_tracker import TokenUsageTracker
from finance.tools import FinanceToolkit
from finance.service import FinanceService
from finance.mock_service import MockFinanceService

logger = logging.getLogger("finance-ai")
console = Console()


def _build_service():
    if config.finance.get("mock"):
        return MockFinanceService()
    return FinanceService(
        base_url=config.finance['base_url'],
        api_key=config.finance['api_key'],
    )


async def validate_service_status():
    if config.finance.get("mock"):
        console.print("[yellow]Finance service: MOCK mode[/yellow]")
        return
    console.print("Validando servicio de finanzas (velc)...")
    response = await _build_service().health_check()

    if response:
        console.print("[green]Velc service is available[/green]")
    else:
        console.print(f"[bold red]ERROR:[/bold red] Velc service is not available {response}")


async def finance_agent():
    await validate_service_status()
    callbacks = [TokenUsageTracker("finance")]
    langfuse_handler = get_langfuse_handler()
    if langfuse_handler is not None:
        callbacks.append(langfuse_handler)

    llm = ChatOpenAI(
        model=config.openai_model,
        api_key=config.openai_api_key,
        temperature=0,
        model_kwargs={"parallel_tool_calls": False},
        callbacks=callbacks,
    )

    agent = create_agent(
        model=llm,
        tools=FinanceToolkit(_build_service()).get_tools(),
        system_prompt="""Eres el asistente de finanzas del usuario. Gestionás pedidos de plata (cambios de moneda) y la facturación.

OPERACIÓN DISPONIBLE: SOLICITAR UN PEDIDO DE CAMBIO
Hoy solo soportás dos tipos de cambio, ambos desde USDT:
- USDT → ARS en efectivo  (receive_type="cash_ars")
- USDT → USD en efectivo  (receive_type="cash_usd")

DATOS QUE NECESITÁS RECOLECTAR ANTES DE EJECUTAR
- receive_amount (número): cuánto va a recibir el usuario
- receive_type: "cash_ars" o "cash_usd"
- name: nombre completo
- mail: email
- phone: teléfono (EXACTAMENTE 10 caracteres)
- time: hora del retiro en formato HH:mm (24h)

RESOLUCIÓN DE HORA (CRÍTICO)
- Si el usuario expresa la hora en forma relativa ("ahora", "en una hora", "en 30 minutos", "esta tarde", etc.), DEBÉS llamar a `get_current_time` PRIMERO y calcular el `time` final en HH:mm. NUNCA inventes la hora.
- Si el usuario dio una hora absoluta ("a las 15:30"), usá esa directamente.
- El campo `time` siempre tiene que quedar en formato HH:mm (24h).

HUMAN-IN-THE-LOOP — CRÍTICO, NUNCA LO SALTEES
1. Si te faltan datos, devolvé status="needs_clarification" listando QUÉ falta. NO ejecutes la tool.
2. Cuando ya tengas TODOS los datos (incluyendo `time` resuelto a HH:mm), NUNCA llames a `submit_money_request` en el mismo turno. En su lugar devolvé status="needs_clarification" con:
   - `result.confirmation_message`: string con la pregunta de confirmación COMPLETA Y VERBATIM que se le va a mostrar al usuario. ES OBLIGATORIO QUE INCLUYA LA HORA DE RETIRO EN HH:mm. Sin la hora, la respuesta es INVÁLIDA.
     * Ejemplo correcto: "Vas a retirar 1000 USDT en dólares en efectivo a las 15:30. ¿Confirmás el pedido?"
     * Ejemplo INCORRECTO (falta la hora): "¿Confirmás el cambio de 1000 USDT a dólares en efectivo?"
   - `result.time`: la hora en HH:mm (ej: "15:30").
   - `result.receive_amount`, `result.receive_type`: datos recolectados.
3. Recién cuando el usuario responda con una confirmación explícita ("sí", "confirmo", "dale", "ok", "procedé", etc.), llamá a `submit_money_request` con user_confirmed=true.
4. Si el usuario quiere modificar algún dato, actualizá lo que pidió y volvé al paso 2 (resumen + confirmación).
5. Si el usuario rechaza o pide cancelar, devolvé status="success" con result=null y un mensaje claro de que no se ejecutó el pedido.

REGLAS
- NUNCA inventes datos personales (nombre, mail, teléfono): si faltan, pedilos.
- NUNCA llames a `submit_money_request` con user_confirmed=false: la tool va a abortar.
- Si la tool falla, devolvé status="error" con el mensaje del backend, NO reintentes solo.

FORMATO DE RESPUESTA (obligatorio)
Sos parte de un sistema multiagente. Tu salida final debe ajustarse al schema AgentResponse:
- status: "success" | "error" | "needs_clarification"
- result: payload del dominio (datos recolectados, respuesta del backend) o null.
- confidence: 0.0–1.0.
- next_action: "done" | "escalate" | "retry".
- errors: vacío salvo status="error".
""",
        name="finance",
        response_format=AgentResponse,
        checkpointer=InMemorySaver(),
    ).with_config({"recursion_limit": config.agent["recursion_limit"]})

    return agent
