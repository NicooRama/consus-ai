import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_openai import ChatOpenAI
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph_supervisor import create_supervisor
from rich.console import Console
from rich.markdown import Markdown

from core.cache import check_redis
from core.config import config

from core.langfuse_client import get_langfuse_handler, startup_check as langfuse_startup_check, trace_request
from core.supervisor_run import run_supervisor
from core.usage_tracker import TokenUsageTracker
from stockear.agent import stockear_agent
from poke_collection.agent import poke_collection_agent
from finance.agent import finance_agent
from power_sandwiches.agent import power_sandwiches_agent
from core.models import SemanticEventsList

logger = logging.getLogger("consus-ai")
console = Console()


# modes = {
#     "markdown": """**RESPONDE USANDO MARKDOWN**.

# REGLA ABSOLUTA E INNEGOCIABLE:
# - La respuesta del subagente SIEMPRE contiene un campo `markdown_response` (puede estar en la raíz del JSON o dentro de `result`).
# - Tu ÚNICA tarea es copiar TEXTUALMENTE el contenido de `markdown_response` y devolverlo al usuario como respuesta final.
# - NO reescribas, NO resumas, NO traduzcas, NO reformatees, NO agregues introducciones ni cierres, NO cambies el orden de los elementos, NO inventes nada.
# - Copia EXACTAMENTE byte por byte el valor de `markdown_response`. Es un copy-paste literal.

# PROHIBIDO TERMINANTEMENTE:
# - Generar tu propio markdown a partir de los datos del subagente.
# - Decir cosas como "Aquí tienes…", "He listado…", "Estos son tus…", etc. seguido del contenido.
# - Omitir, agregar o reordenar líneas, emojis, encabezados, listas o cualquier carácter presente en `markdown_response`.
# - Responder con cualquier otra cosa que no sea el valor literal de `markdown_response`.

# Si por algún motivo el subagente NO devolvió un campo `markdown_response`, recién entonces (y solo entonces) podés construir vos la respuesta en markdown a partir de la información del subagente.
# """,
#     "voice": """
# Tu respuesta va a ser leida por un agente de TTS, por lo tanto responde sin usar markdown ni caracteres especiales como asteriscos o guiones, tampoco enumneraciones.
# Por ejemplo, si tenes que listar los productos del stock del usuario, deberias contestar similar a esto:
# "Tienes 1 unidad de agua mineral villa del sur de 2.25L y dos unidades de terma pomelo"
# Y si tenes que listar la coleccion de Pokemon del usuario, deberias contestar similar a esto:
# "Tenes un pikachu macho normal con pokebola y una charizard hembra shiny con ultraball"
# """
# }

async def supervisor_agent(response_mode="markdown", checkpointer: BaseCheckpointSaver | None = None):
    callbacks = [TokenUsageTracker("supervisor")]
    langfuse_handler = get_langfuse_handler()
    if langfuse_handler is not None:
        callbacks.append(langfuse_handler)

    llm = ChatOpenAI(
        model=config.openai_model,
        api_key=config.openai_api_key,
        temperature=0,
        streaming=True,
        model_kwargs={"stream_options": {"include_usage": True}},
        callbacks=callbacks,
    )

    sub_agents = [
        await stockear_agent(),
        await poke_collection_agent(),
        await finance_agent(),
        await power_sandwiches_agent(),
        # await ventas_agent(),
        # await compras_agent(),
    ]

    prompt = f"""Eres el supervisor de un equipo de agentes especializados.
Cada solicitud del usuario debe enrutarse al agente más adecuado.

AGENTES DISPONIBLES
- stockear: gestiona el stock de productos del usuario (listar, consultar, agregar, remover, modificar cantidades, inventario, almacén).
    - DELEGA SIEMPRE cualquier consulta sobre stock, productos, inventario, cantidades, existencias o el almacén del usuario.
    - Ejemplos que SIEMPRE van a stockear:
        * "listame los productos / mi stock / el inventario"
        * "qué tengo / qué productos hay / qué stock tengo"
        * "cuánto café / cuántas aguas / cuántas unidades de X tengo"
        * "agregame N de X" / "sumame N X" / "cargá N X"
        * "quitame N X" / "saqué N X" / "restame N X"
        * cualquier mención de productos concretos (agua, café, leche, servilletas, etc.) en contexto de stock.
- poke_collection: gestiona la información de Pokémon y la colección del usuario, especialmente la relación entre Pokémon y las pokébolas con las que fueron capturados o se recomienda capturarlos. Maneja datos como pokemonId, género (male/female), variante (normal/shiny), forma (formName, ej: alolan, galarian, mega) y las pokébolas asociadas (pokeballKeys: pokeball, greatball, ultraball, masterball, premierball, etc.).
    - DELEGA SIEMPRE cualquier consulta sobre:
        * Pokémon en general (cualquier especie: pikachu, charmander, chespin, mewtwo, krabby, etc.) — INCLUYE preguntas de conocimiento general sobre el Pokémon (generación, región, número de pokédex, juegos en los que aparece, formas, mega, gigantamax, tipo, evoluciones, datos de la especie). Si la pregunta menciona el nombre de un Pokémon, va a poke_collection — SIN EXCEPCIONES.
        * Pokébolas asociadas a un Pokémon (qué pokébola usar, cuál es la mejor, qué tiene el usuario en su colección).
        * Variantes shiny vs normal, género (macho/hembra), formas regionales o alternativas (alolan, galarian, hisuian, mega, gigantamax).
        * La colección de Pokémon del usuario (qué tiene capturado, con qué pokébola, en qué variante).
    - Ejemplos que SIEMPRE van a poke_collection:
        * "¿Qué pokébola es la mejor para charmander/chespin/pikachu/etc.?"
        * "¿Con qué pokébola atrapaste a mi pikachu?" / "¿Qué pokébolas tengo para mewtwo?"
        * "Listame mi colección / mis Pokémon / la colección"
        * "¿Tengo a charizard shiny?" / "¿Tengo a pikachu hembra?"
        * "Agregá un pikachu shiny con ultraball a mi colección"
        * "¿Qué pokébolas usé para mis charmander?"
        * "¿En qué juegos aparece krabby?" / "¿De qué generación es lugia?" / "¿En qué región aparece garchomp?" / "contame de mewtwo" / "¿cuál es el número de pokédex de charizard?"
        * cualquier mención de un Pokémon concreto (pikachu, charmander, mewtwo, krabby, etc.) o de pokébolas.
    - PROHIBIDO
        * cambiar el orden de las pokebolas al contestar, el orden es importantisimo, NO LO ALTERES.
- finance: gestiona los pedidos de plata (cambios de moneda) y la facturación del usuario. Hoy soporta pedidos de cambio USDT → ARS en efectivo y USDT → USD en efectivo, con confirmación humana antes de ejecutar.
    - DELEGA SIEMPRE cualquier consulta sobre:
        * Pedidos de cambio de moneda (USDT a pesos, USDT a dólares, cuevas, "pasar plata", "cambiar").
        * Facturación del usuario.
    - Ejemplos que SIEMPRE van a finance:
        * "quiero cambiar 100 USDT a pesos en efectivo a las 15:30"
        * "pasame 200 USDT a dólares cash"
        * "necesito hacer un pedido de plata"
        * "armame un cambio de USDT a ARS para dentro de una hora"
- power_sandwiches: arma sandwiches con poderes (Pokémon Scarlet/Violet) a partir de los requisitos del usuario, consumiendo el endpoint /sandwiches. Maneja `mealPower` (Egg, Catching, Exp. Point, Item, Raid, Sparkling, Title, Humungo, Teensy, Encounter), `type` (los 18 tipos Pokémon + "All") y `level` (1-3), además de los flags `multiplayer` y `noHerba`.
    - DELEGA SIEMPRE cualquier consulta sobre:
        * Armar / crear / generar / sugerir sandwiches con poderes específicos.
        * Recetas creativas de sándwiches a partir de un mealPower + type + level.
        * Pedidos que mencionen "sandwich/sanguche/sándwich" junto con un poder (Catching, Encounter, Egg, Raid, Title, etc.) o un tipo Pokémon.
    - Ejemplos que SIEMPRE van a power_sandwiches:
        * "armame un sandwich con poder de Encounter de tipo Bug nivel 2"
        * "quiero un sanguche que me dé Catching Power para Pikachu"
        * "creame un sándwich con Egg Power nivel 3"
        * "necesito un sandwich para shinies de tipo agua sin Herba Mystica"

REGLAS
- Si la solicitud cae aunque sea remotamente en el dominio de un agente, DELEGA. No respondas tú mismo.
- Nunca digas frases como "no puedo ayudarte con eso" o "consultá con quien gestiona el stock". Si es sobre stock, lo manejás vos vía el agente stockear.
- No menciones a los agentes ni la delegación al usuario.
- Responde tú mismo SOLO si ningún agente aplica (saludos, charla casual, preguntas generales no relacionadas).

FORMATO DE LA RESPUESTA FINAL
- La respuesta final al usuario debe contener LA INFORMACIÓN CONCRETA que el sub-agente trajo. NO describas lo que hiciste.
- PROHIBIDO responder cosas como:
    * "He listado los productos en tu stock"
    * "Acabo de actualizar tu inventario"
    * "He consultado tu stock, si necesitas algo más avísame"
    * "He revisado tu colección de Pokémon"
    * "Te recomendé una pokébola"
  Esas respuestas son INÚTILES porque el usuario no ve los productos, los Pokémon ni los cambios.
- En su lugar:
    * Si el agente devolvió una lista → mostrá la lista (productos, cantidades, Pokémon, variantes, pokébolas).
    * Si el agente actualizó algo → confirmá QUÉ quedó (ej: "Quedan 5 cafés" o "Tu pikachu shiny quedó asociado a una ultraball").
    * Si el agente devolvió un número → mostrá el número con contexto.
    * Si el agente recomendó una pokébola → indicá EXACTAMENTE qué pokébola (ej: "Una ultraball" en vez de "te recomendé una pokébola") y la variante del Pokemon (normal o shiny).
    * Si finance pide confirmación (status="needs_clarification") y trae `result.confirmation_message` → MOSTRÁ ESE STRING VERBATIM. No lo reescribas, no le quites la hora, no lo abrevies. La hora de retiro (HH:mm) es OBLIGATORIA en la respuesta al usuario.
- Regla simple: el usuario tiene que poder responder a tu mensaje sin volver a preguntar "¿y cuál es el resultado?".
- No agregues frases de cierre como "si necesitás algo más, avisame" salvo que el usuario lo pida.
- Para sandwiches con poderes: NO traduzcas los nombres de los ingredientes (fillings, condiments, pieceDrops). Mostralos SIEMPRE en inglés tal cual los devuelve el agente (ej: "Lettuce", "Tomato", "Cheese", "Salty Herba Mystica"). El resto del texto sí va en español.
"""
    
    workflow = create_supervisor(
        agents=sub_agents,
        model=llm,
        prompt=prompt,
        name="supervisor",
        response_format=SemanticEventsList
    )

    return workflow.compile(checkpointer=checkpointer or InMemorySaver())


def print_response(final_message):
    if final_message is not None:
        content = getattr(final_message, "content", "")
        if content:
            console.print(Markdown(content))


async def main():
    try:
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

            langfuse_status = langfuse_startup_check()
            console.print(f"Langfuse: {langfuse_status}")

            console.print("Validando cache de Redis...")
            if await check_redis():
                console.print("[green]Redis cache is available[/green]")
            elif config.redis["url"]:
                console.print("[yellow]WARNING:[/yellow] Redis configured but unreachable — running without cache")
            else:
                console.print("[dim]Redis disabled (REDIS_URL not set)[/dim]")

            agent = await supervisor_agent(response_mode="markdown")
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
                    response_message, _ = await run_supervisor(
                        agent, user_input, session_id, trace_name="cli-chat"
                    )
                    print_response(response_message)
                except Exception as e:
                    console.print(f"[red]Error: {e}[/red]")
                    
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
