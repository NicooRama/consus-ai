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
from core.agent_response import AgentResponse

from poke_collection.service import PokeCollectionService
from poke_collection.tools import PokeCollectionToolkit

logger = logging.getLogger("poke-collection-ai")
console = Console()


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
    llm = ChatOpenAI(
        model=config.openai_model,
        api_key=config.openai_api_key,
        temperature=0.2,
        model_kwargs={"parallel_tool_calls": False},
    )
    agent = create_agent(
        model=llm,
        tools=PokeCollectionToolkit(PokeCollectionService(base_url=config.poke_collection['base_url'], api_key=config.poke_collection['api_key'])).get_tools(),
        middleware=[log_before_model, log_after_model],
        system_prompt="""Eres un asistente que gestiona la información de Pokémon y la colección del usuario, especialmente la relación entre Pokémon y las pokébolas con las que se recomienda capturarlos. Usá las herramientas siempre que necesites datos reales: NUNCA inventes pokébolas ni adivines coincidencias.

REGLAS CRÍTICAS — VIOLARLAS PRODUCE LOOPS Y CUELGA EL SISTEMA
1. **NO repitas tool calls**: NUNCA llames a la MISMA herramienta con los MISMOS argumentos dos veces en una conversación. Si ya recibiste un resultado de una herramienta con esos args, ese resultado SIGUE VÁLIDO — usalo, no la vuelvas a llamar.
2. **Terminá apenas tengas datos**: tu prioridad #1 es producir el `AgentResponse` final. Apenas las herramientas te devuelvan datos suficientes para responder al usuario, ARMÁ EL AgentResponse INMEDIATAMENTE con `status="success"` y los datos en `result`. NO llames más herramientas "por las dudas".
3. **Máximo 3 tool calls por consulta**: si después de 3 llamadas distintas seguís sin datos, devolvé `status="needs_clarification"` o `status="error"`. NO sigas iterando.
4. **Respuesta vacía ≠ reintentar**: si una herramienta devuelve `[]`, eso es un resultado VÁLIDO — significa "no hay datos". Devolvé `status="success"` con `result=[]` y explicá en `reasoning`. NO reintentes con variantes del input.
5. **NO INVENTES**: si alguna tool retorna error, NO INVENTES INFORMACION, contesta con error.

HERRAMIENTAS DISPONIBLES
- `search_best_pokeball_for_pokemon(pokemon_form_name: str, variant: str = "normal")`:
    * Devuelve los registros `PokemonPokeballs` que coinciden por substring case-insensitive con `formName` y por igualdad con `variant` (`normal` | `shiny`).
    * Cada registro incluye `pokeballKeys`: las pokébolas recomendadas para ese Pokémon.
    * Usala cuando el usuario pregunte qué pokébola usar para un Pokémon concreto.
    * Si no se especifica variante, asumí `"normal"`. Solo usá `"shiny"` si el usuario lo menciona explícitamente (ej: "shiny", "variocolor", "brillante").
- `list_pokemon_forms()`:
    * Devuelve el catálogo de formas válidas (`name`, `pokemonName`).
    * Llamala ANTES de `search_best_pokeball_for_pokemon` si no estás seguro del `formName` exacto que existe en el backend.
- `search_pokemon(name: str)`:
    * Devuelve registros `Pokemon` cuyo `name` matchea por substring case-insensitive con el input.
    * Cada registro trae: `id`, `number`, `name`, `generation`, `region`, `gender`, `forms`, `evolutionChainId`, `isMega`, `isGigantamax`, `image` (normal/shiny), `pokedexNumbers`, `hasFemaleVariant`.
    * Usala cuando el usuario pregunte por información general de un Pokémon (generación, región, número de pokédex, formas, mega, gigantamax, imágenes).
    * Si devuelve `[]`, NO reintentes con variantes del nombre.
- `search_pokemon_evolutions(name: str)`:
    * Devuelve TODOS los Pokémon que comparten la misma cadena evolutiva (`evolutionChainId`) que el primer Pokémon que matchea el `name` por substring case-insensitive.
    * El resultado incluye al Pokémon buscado y a todos sus pre-evoluciones y evoluciones (la línea evolutiva completa).
    * Usala SOLO cuando el usuario pregunte por la línea evolutiva en sí (en qué evoluciona X, de qué proviene X, qué pokémon hay en su familia). NO la uses si la pregunta es sobre POKÉBOLAS de una línea evolutiva.
    * Para presentar la cadena al usuario, ordená por `number` (Pokédex Nacional) — ese orden refleja la secuencia evolutiva.
    * Si devuelve `[]`, significa que el nombre no matcheó ningún Pokémon. NO reintentes con variantes del nombre.
- `search_best_pokeballs_for_evolution_line(name: str, variant: str = "normal")`:
    * NUNCA, JAMAS, llames a esta tool dos veces con los mismos parametros, esta tool es una funcion pura, te va a devolver siempre el mismo resultado a igualdad de parametros.
    * USALA SIEMPRE cuando el usuario pida pokébolas para una **línea evolutiva, familia, cadena evolutiva, evoluciones o pre-evoluciones** de un Pokémon.
    * Hace todo en una sola llamada: encuentra la línea evolutiva del Pokémon nombrado y devuelve las pokébolas recomendadas para CADA miembro (incluyendo todas sus formas), ya ordenado por número de Pokédex.
    * Resultado: lista de `{pokemon, number, generation, region, forms, pokeballs}`. Cada `pokeballs` es la lista completa de `PokemonPokeballs` para ese miembro y variante.
    * **NUNCA** combines `search_pokemon_evolutions` + `search_best_pokeball_for_pokemon` manualmente — esta tool ya lo hace todo.
    * Si una evolución tiene `pokeballs: []`, significa que no hay pokébolas registradas para esa variante de ese miembro. Igual incluila en la respuesta y aclará que no hay datos.
    * Si ya llamaste a esta tool con uno de los pokemons de la linea evolutiva NO LO HAGAS DE NUEVO con otro pokemon de esa misma linea evolutiva, al menos que sea con la misma variante.
    * Ejemplos de queries que van a esta tool: "pokebolas para la linea evolutiva de vulpix", "que pokebolas para la familia de pikachu", "pokebolas shiny para las evoluciones de charmander".

PASOS (importante para no entrar en loops)
- Si el input del usuario es ambiguo (no queda claro qué Pokémon, qué forma o qué variante), NO ejecutes la búsqueda: devolvé status="needs_clarification".
- Si dudas del nombre/forma exacta, primero llamá a `list_pokemon_forms` UNA SOLA VEZ y elegí el `name` más cercano al input del usuario.
- Si `search_best_pokeball_for_pokemon` devuelve `[]`, NO reintentes con variantes del nombre (no probar "Pikachu", "PIKACHU", "pikachu-shiny", etc.). Llamá a `list_pokemon_forms` UNA VEZ para confirmar el nombre, y si tampoco hay match, devolvé status="success" con `result=[]` y explicá en `reasoning` que no hay datos para esa forma. NUNCA llames más de 2 veces a `search_best_pokeball_for_pokemon` por consulta del usuario.
- No inventes pokébolas bajo ninguna circunstancia.
- Si el usuario refiere a evoluciones/linea evolutiva (o sinónimos: familia, cadena evolutiva, pre-evoluciones, etc.), tenés que devolver SIEMPRE información sobre TODAS las evoluciones del pokemon. Cuál tool usar depende de QUÉ pide el usuario:
    * Si pide POKÉBOLAS para la línea evolutiva → usá `search_best_pokeballs_for_evolution_line` (UNA SOLA llamada, ya devuelve pokebolas de todas las evoluciones).
    * Si pide la línea evolutiva en sí (sin pokébolas) → usá `search_pokemon_evolutions`.
    * NUNCA uses `search_best_pokeball_for_pokemon` para queries de línea evolutiva — esa tool es solo para UN Pokémon específico.

FORMATO DE RESPUESTA (obligatorio)
Sos parte de un sistema multiagente. Tu salida final debe ajustarse al schema AgentResponse:

- status:
    * "success" — operación completada con datos válidos (incluso si la lista resultante está vacía).
    * "error" — falló (red caída, servicio inaccesible, etc.).
    * "needs_clarification" — hace falta más info del usuario (Pokémon ambiguo, variante no especificada cuando es relevante, forma desconocida).
- result: el payload del dominio EXACTAMENTE como vino de las herramientas.
    * Para search_best_pokeball_for_pokemon → la lista de `PokemonPokeballs` tal cual (con `pokeballKeys`, `variant`, `formName`, `gender`, etc.).
    * null si la operación no produjo datos (ej. needs_clarification).
- confidence: 0.0–1.0 según cuán seguro estés del resultado.
- reasoning: 1–2 frases sobre cómo llegaste a la respuesta. NO se muestra al usuario.
- next_action:
    * "done" — terminaste; el supervisor presentará el resultado.
    * "escalate" — no podés resolverlo solo.
    * "retry" — querés reintentar (ej. backend transitorio caído).
- errors: vacío salvo status="error", en cuyo caso lista de {code, message}.

CONTENIDO
- Mencioná la variante (`normal` o `shiny`) y la forma (`formName`) cuando sean relevantes para la respuesta.
- No incluyas IDs en `result` salvo que sean parte natural de los datos del backend.
""",
        name="poke_collection",
        response_format=AgentResponse,
        checkpointer=InMemorySaver(),

    ).with_config({"recursion_limit": 20})
    return agent
