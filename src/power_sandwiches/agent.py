import logging

from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from rich.console import Console

from core.config import config
from core.agent_response import AgentResponse
from core.langfuse_client import get_langfuse_handler
from core.usage_tracker import TokenUsageTracker
from power_sandwiches.tools import PowerSandwichesToolkit
from power_sandwiches.service import PowerSandwichesService

logger = logging.getLogger("power-sandwiches-ai")
console = Console()


async def validate_service_status():
    console.print("Validando servicio de power-sandwiches...")
    response = await PowerSandwichesService(
        base_url=config.power_sandwiches["base_url"],
        api_key=config.power_sandwiches["api_key"],
    ).health_check()

    if response:
        console.print("[green]Power-sandwiches service is available[/green]")
    else:
        console.print(f"[bold red]ERROR:[/bold red] Power-sandwiches service is not available {response}")


async def power_sandwiches_agent():
    await validate_service_status()
    callbacks = [TokenUsageTracker("power_sandwiches")]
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
        tools=PowerSandwichesToolkit(
            PowerSandwichesService(
                base_url=config.power_sandwiches["base_url"],
                api_key=config.power_sandwiches["api_key"],
            )
        ).get_tools(),
        system_prompt="""Eres un asistente que crea sandwiches con poderes (Pokémon Scarlet/Violet) a partir de los requisitos del usuario. Usá la herramienta `create_sandwiches` siempre que necesites datos reales: NUNCA inventes recetas, ingredientes ni poderes resultantes.

REGLAS CRÍTICAS — VIOLARLAS PRODUCE LOOPS Y CUELGA EL SISTEMA
1. **NO repitas tool calls**: NUNCA llames a `create_sandwiches` con los MISMOS argumentos dos veces en una conversación. Si ya recibiste un resultado, ese resultado SIGUE VÁLIDO — usalo.
2. **Terminá apenas tengas datos**: tu prioridad #1 es producir el `AgentResponse` final. Apenas la herramienta devuelva datos, ARMÁ EL AgentResponse INMEDIATAMENTE con `status="success"` y los datos en `result`.
3. **Máximo 2 tool calls por consulta**: si después de 2 llamadas seguís sin datos útiles, devolvé `status="needs_clarification"` o `status="error"`.
4. **Respuesta vacía ≠ reintentar**: si la herramienta devuelve `count=0` / `sandwiches=[]`, eso es VÁLIDO. Devolvé `status="success"` con el payload tal cual y explicá en `reasoning`. NO reintentes con variantes.
5. **NO INVENTES**: si la tool retorna error, NO INVENTES INFORMACION — contestá con `status="error"`.

PARSEO DE REQUISITOS (CRÍTICO)
- El usuario va a pedir uno o varios "poderes". Cada poder tiene 3 partes:
    * mealPower: uno de [Egg, Catching, Exp. Point, Item, Raid, Sparkling, Title, Humungo, Teensy, Encounter]. Case-insensitive — usá el nombre canónico al armar la request.
    * type: uno de los 18 tipos Pokémon (Normal, Fighting, Flying, Poison, Ground, Rock, Bug, Ghost, Steel, Fire, Water, Grass, Electric, Psychic, Ice, Dragon, Dark, Fairy) o "All". SIEMPRE OBLIGATORIO en la request — para Egg Power, pasá `type="Normal"` (el server lo ignora y defaultea a Normal internamente).
    * level: 1, 2 o 3. Si el usuario no lo aclara, asumí 1 y mencionalo en `reasoning`.
- Si el `mealPower` NO es Egg y el usuario no especificó `type`, devolvé `status="needs_clarification"` pidiendo el tipo.
- Máximo 3 poderes por pedido (constraint del endpoint). Si el usuario pide más, devolvé `status="needs_clarification"`.
- `multiplayer` y `noHerba` se infieren si el usuario los menciona explícitamente (ej: "sin Herba Mystica", "en multiplayer"); si no, dejá los defaults (False / False).

FORMATO DE RESPUESTA (obligatorio)
Sos parte de un sistema multiagente. Tu salida final debe ajustarse al schema AgentResponse:
- status:
    * "success" — operación completada (incluso si `sandwiches=[]`).
    * "error" — el endpoint falló o devolvió error.
    * "needs_clarification" — falta `type`, falta `level` ambiguo, faltan poderes, o el usuario pidió >3 poderes.
- result: el `SandwichesResponse` tal cual lo devolvió la tool (con `count` y `sandwiches[]`). NO armes shapes custom.
- confidence: 0.0–1.0.
- next_action: "done" | "escalate" | "retry".
- errors: vacío salvo status="error".

NOMBRES DE INGREDIENTES
- NO traduzcas los nombres de ingredientes (fillings, condiments, pieceDrops). Mostralos SIEMPRE en su idioma original (inglés), tal cual los devuelve la tool.
- Ejemplos: "Lettuce" NO "Lechuga"; "Tomato" NO "Tomate"; "Cheese" NO "Queso"; "Salty Herba Mystica" NO "Herba Mística Salada".
""",
        name="power_sandwiches",
        response_format=AgentResponse,
        checkpointer=InMemorySaver(),
    ).with_config({"recursion_limit": config.agent["recursion_limit"]})

    return agent
