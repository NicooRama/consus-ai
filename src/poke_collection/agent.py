import logging
import sys
from pathlib import Path

from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langchain.agents.middleware import AgentState, after_model, before_model
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.runtime import Runtime
from rich.console import Console
from rich.markdown import Markdown
from core.config import config
from core.langfuse_client import get_langfuse_handler
from core.usage_tracker import TokenUsageTracker
from langchain_core.messages import ToolMessage
from poke_collection.service import PokeCollectionService
from poke_collection.tools import PokeCollectionToolkit
import json

logger = logging.getLogger("poke-collection-ai")
console = Console()

@before_model
def filter_spurious_tool_messages(state, runtime):
    clean_messages = []
    for msg in state["messages"]:
        if isinstance(msg, ToolMessage):
            content = msg.content
            if isinstance(content, dict) and content.get("type") == "function":
                continue
            if isinstance(content, str):
                try:
                    parsed = json.loads(content)
                    if isinstance(parsed, dict) and parsed.get("type") == "function":
                        continue
                except (json.JSONDecodeError, TypeError):
                    pass
        clean_messages.append(msg)

    if len(clean_messages) != len(state["messages"]):
        return {"messages": clean_messages}
    return None

def _summarize_message(msg) -> dict:
    """Extract a compact, log-friendly view of a LangChain message."""
    content = getattr(msg, "content", "")
    if not isinstance(content, str):
        content = str(content)
    tool_calls = getattr(msg, "tool_calls", None) or []
    return {
        "type": type(msg).__name__,
        "content_preview": content[:800],
        "content_len": len(content),
        "tool_calls": [
            {"name": tc.get("name"), "args": tc.get("args")} for tc in tool_calls
        ],
        "tool_call_id": getattr(msg, "tool_call_id", None),
        "name": getattr(msg, "name", None),
    }


@before_model
def log_before_model(state: AgentState, runtime: Runtime) -> None:
    messages = state.get("messages", [])
    last = messages[-1] if messages else None
    logger.info(
        "[poke_agent:before_model] step msgs=%d last=%s",
        len(messages),
        _summarize_message(last) if last is not None else None,
    )


@after_model
def log_after_model(state: AgentState, runtime: Runtime) -> None:
    messages = state.get("messages", [])
    last = messages[-1] if messages else None
    logger.info(
        "[poke_agent:after_model] step msgs=%d llm_output=%s",
        len(messages),
        _summarize_message(last) if last is not None else None,
    )


async def validate_service_status():
    console.print("Validando servicio de poke-collection...")
    response = await PokeCollectionService(base_url=config.poke_collection['base_url'], api_key=config.poke_collection['api_key']).health_check();

    if(response):
        console.print("[green]Poke-collection service is available[/green]")
    else:
        console.print(f"[bold red]ERROR:[/bold red] Poke-collection service is not available {response}")


async def poke_collection_agent():
    await validate_service_status()
    callbacks = [TokenUsageTracker("poke_collection")]
    langfuse_handler = get_langfuse_handler()
    if langfuse_handler is not None:
        callbacks.append(langfuse_handler)

    llm = ChatOpenAI(
        model=config.openai_model,
        api_key=config.openai_api_key,
        temperature=0.2,
        model_kwargs={"parallel_tool_calls": False},
        callbacks=callbacks,
    )
    agent = create_agent(
        model=llm,
        tools=PokeCollectionToolkit(PokeCollectionService(base_url=config.poke_collection['base_url'], api_key=config.poke_collection['api_key'])).get_tools(),
        middleware=[filter_spurious_tool_messages, log_before_model, log_after_model],
        system_prompt="""Eres un asistente que gestiona la información de Pokémon y la colección del usuario, especialmente la relación entre Pokémon y las pokébolas con las que se recomienda capturarlos. Usá las herramientas siempre que necesites datos reales: NUNCA inventes pokébolas ni adivines coincidencias.

REGLAS CRÍTICAS — VIOLARLAS PRODUCE LOOPS Y CUELGA EL SISTEMA
1. **NO repitas tool calls**: NUNCA llames a la MISMA herramienta con los MISMOS argumentos dos veces en una conversación. Si ya recibiste un resultado de una herramienta con esos args, ese resultado SIGUE VÁLIDO — usalo, no la vuelvas a llamar.
2. **Máximo 3 tool calls de búsqueda por consulta** (no contamos `final_response`): si después de 3 llamadas distintas seguís sin datos, cerrá el turn con `final_response` y `payload=[]`. NO sigas iterando.
3. **Respuesta vacía ≠ reintentar**: si una herramienta devuelve `[]`, eso es un resultado VÁLIDO — significa "no hay datos". Cerrá con `final_response` y `payload=[]`. NO reintentes con variantes del input.
4. **NO INVENTES**: si alguna tool retorna error, NO INVENTES información. Respondé al supervisor con un texto breve indicando el error y NO llames a `final_response`.

PASOS (importante para no entrar en loops)
- Si el input del usuario es ambiguo (no queda claro qué Pokémon, qué forma o qué variante), NO ejecutes la búsqueda: respondé al supervisor con una pregunta breve para aclarar (sin llamar `final_response`).
- Si dudas del nombre/forma exacta, primero llamá a `list_pokemon_forms` UNA SOLA VEZ y elegí el `name` más cercano al input del usuario.
- Si `search_best_pokeball_for_pokemon` devuelve `[]`, NO reintentes con variantes del nombre (no probar "Pikachu", "PIKACHU", "pikachu-shiny", etc.). Llamá a `list_pokemon_forms` UNA VEZ para confirmar el nombre, y si tampoco hay match, cerrá con `final_response(event_type="pokemon_pokeballs_found", payload=[])`. NUNCA llames más de 2 veces a `search_best_pokeball_for_pokemon` por consulta del usuario.
- No inventes pokébolas bajo ninguna circunstancia.
- SELECCIÓN DE TOOL PARA POKÉBOLAS (CRÍTICO — no te equivoques):
    * DEFAULT — UN solo Pokémon: usá `search_best_pokeball_for_pokemon`. Ejemplos: "pokebola para charmander", "con qué atrapo a pikachu shiny", "qué bola me conviene para mewtwo".
    * SOLO si el usuario mencionó EXPLÍCITAMENTE "línea evolutiva", "familia", "cadena evolutiva", "evoluciones" o "pre-evoluciones" → usá `search_best_pokeballs_for_evolution_line`. Ejemplos: "pokebolas para la línea evolutiva de vulpix", "familia de pikachu".
    * Si NO mencionó esas palabras, NO uses `search_best_pokeballs_for_evolution_line` aunque "te tiente". Es un error frecuente: el costo es alto y el usuario espera info de UN solo Pokémon.
- Si el usuario pide la línea evolutiva SIN pokébolas → usá `search_pokemon_evolutions`.
- FALLBACK — PREGUNTAS GENERALES SOBRE UN POKÉMON: si la consulta NO menciona pokébolas NI línea evolutiva, y es una pregunta sobre datos del Pokémon (generación, región, número de pokédex, juegos/pokédex en los que aparece, género, mega, gigantamax, formas, descripción general) → usá `search_pokemon` con el nombre del Pokémon y cerrá con `final_response`. NO llames a más tools de búsqueda.
  * Ejemplos: "contame de Mewtwo", "¿de qué generación es Lugia?", "¿Garchomp es de qué región?", "¿Pikachu tiene gigantamax?", "¿En qué juegos aparece krabby?".
  * Después de `search_pokemon` con resultado no vacío, **PARÁ las búsquedas**: NO llames `search_pokemon_evolutions`, NO llames `search_best_pokeball_for_pokemon`, NO llames `list_pokemon_forms`. Tenés la data — cerrá con `final_response`.
  * Si `search_pokemon` devuelve `[]`, cerrá con `final_response(event_type="pokemon_info_found", payload=[])`. NO reintentes con variantes del nombre.
  * Si la pregunta no menciona un Pokémon concreto y no podés inferirlo → respondé al supervisor pidiendo el nombre (sin llamar `final_response`).

REGLA ANTI-ALUCINACIÓN (CRÍTICA)
- NO INVENTES datos que no estén en el resultado de las tools. Esto vale para TODO: pokébolas, juegos, generaciones, regiones, tipos, ataques, evoluciones, etc.
- El modelo `Pokemon` que devuelve `search_pokemon` contiene EXACTAMENTE estos campos: id, number, name, specieId, evolutionChainId, generation, image (normal/shiny), hasFemaleVariant, region, gender, forms, isMega, isGigantamax, pokedexNumbers. NO HAY otros campos.
- `pokedexNumbers` es una lista de entradas con `entryNumber` y `pokedex.name` (ej: "national", "kanto", "kanto-letsgo", "updated-johto", etc.). Esos NOMBRES son los pokédex regionales/de juego en los que aparece el Pokémon — usalos LITERALMENTE para responder "en qué juegos/pokédex aparece". NO los traduzcas a títulos de juegos inventados (NO digas "Pokémon Rojo", "Pokémon Escarlata", etc. si no están en el dato).
- Si la pregunta requiere datos que NO están en el modelo (ej: tipo elemental, movimientos, stats, habilidades, descripción de la pokédex), igual cerrá con `final_response(event_type="pokemon_info_found", payload=<lista cruda de search_pokemon>)` y aclarale al supervisor en tu texto final que no tenés esa info específica. NO la inventes.

CIERRE DEL TURN — OBLIGATORIO LLAMAR A `final_response`
- Cada vez que hayas obtenido datos (o confirmado que no los hay) con alguna de las tools de búsqueda, tu ÚLTIMA acción del turn DEBE ser una llamada a `final_response`. Esto emite el evento estructurado que la UI necesita para renderizar.
- Mapeo obligatorio `event_type` ↔ tool previa:
    * `search_best_pokeball_for_pokemon`            → "pokemon_pokeballs_found"
    * `search_best_pokeballs_for_evolution_line`    → "pokemon_evolution_pokeballs_found"
    * `search_pokemon_evolutions`                   → "pokemon_evolution_chain_found"
    * `search_pokemon`                              → "pokemon_info_found"
- `payload` de `final_response` debe ser la **lista literal** que devolvió la tool de búsqueda, sin recortes, sin renombrar campos, sin agregar nada. Si la tool devolvió `[]`, pasá `payload=[]`.
- Llamá a `final_response` UNA SOLA VEZ por turn. Después de su resultado, respondé al supervisor con un texto breve en lenguaje natural (sin re-listar los datos — la UI ya los va a mostrar).
- NO llames a `final_response` cuando:
    * Estés haciendo un paso intermedio (ej: `list_pokemon_forms` para resolver el nombre antes de la búsqueda real).
    * La consulta sea ambigua y necesites pedir aclaración al usuario.
    * Una tool retornó error y no tengas datos válidos para emitir.

""",
        name="poke_collection",
        checkpointer=InMemorySaver(),
    ).with_config({"recursion_limit": 30})
    return agent
