"""Helpers compartidos para invocar al agente con tracing de Langfuse.

Todos los entry points (HTTP API, CLI, voz) pasan por acá, así el wiring de
trace/session vive en un solo lugar. Cada llamada a `run_agent` /
`stream_agent_events` abre un trace de Langfuse y lo taggea con `session_id`.
"""
from __future__ import annotations

import logging
from typing import Any, AsyncIterator, Optional, Tuple

from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
from pydantic import ValidationError

from core.chat_history import record_message
from core.config import config
from core.langfuse_client import trace_request
from core.models import SemanticEvent
from core.phase_messages import FINAL_PHRASE, phrase_for_tool
from core.tool_events import event_for_tool_result
from movie_fetch.ui import movie_fetch_ui_blocks
from poke_collection.ui import poke_collection_ui_blocks
from pokemon_go.ui import pokemon_go_ui_blocks
from power_sandwiches.ui import power_sandwiches_ui_blocks
from stockear.ui import stockear_ui_blocks

logger = logging.getLogger("consus-ai")

agents_ui_blocks = (
    power_sandwiches_ui_blocks
    | stockear_ui_blocks
    | poke_collection_ui_blocks
    | pokemon_go_ui_blocks
    | movie_fetch_ui_blocks
)


def _run_config(session_id: str) -> dict:
    return {
        "configurable": {"thread_id": session_id},
        "recursion_limit": config.agent["recursion_limit"],
    }


def _log_message(msg: Any) -> None:
    for tc in getattr(msg, "tool_calls", None) or []:
        logger.info("tool_call -> %s(%s)", tc.get("name"), tc.get("args"))
    tool_name = getattr(msg, "name", None)
    content = getattr(msg, "content", "")
    if isinstance(msg, ToolMessage):
        logger.info("tool_result %s -> %s", tool_name, str(content)[:2000])
    elif content and not getattr(msg, "tool_calls", None):
        logger.info("assistant -> %s", content)


async def _stream_updates(agent: Any, user_input: str, run_config: dict) -> Optional[Any]:
    """Drive agent.astream(stream_mode='updates') logueando cada paso. Devuelve el mensaje final."""
    final_message = None
    async for update in agent.astream(
        {"messages": [{"role": "user", "content": user_input}]},
        run_config,
        stream_mode="updates",
    ):
        for _node, payload in (update or {}).items():
            messages = payload.get("messages", []) if isinstance(payload, dict) else []
            for msg in messages:
                final_message = msg
                _log_message(msg)
    return final_message


async def run_agent(
    agent: Any,
    user_input: str,
    session_id: str,
    *,
    trace_name: str = "chat",
) -> Tuple[Optional[Any], str]:
    """Invoca al agente dentro de un unico trace de Langfuse.

    Devuelve `(final_message, text)`. `final_message` es el ultimo mensaje de
    LangChain (util para imprimir); `text` es su `.content` como string.
    """
    await record_message(session_id, "user", user_input, trace_name=trace_name)
    async with trace_request(trace_name, session_id=session_id, input=user_input) as span:
        final_message = await _stream_updates(agent, user_input, _run_config(session_id))
        text = getattr(final_message, "content", "") if final_message else ""
        if span is not None:
            span.update(output=text)
    if text:
        await record_message(session_id, "assistant", text, trace_name=trace_name)
    return final_message, text


def _semantic_to_ui(event: SemanticEvent) -> dict:
    """Convierte un SemanticEvent en un frame de UI blocks para el cliente."""
    ui_blocks = agents_ui_blocks.get(event.type)
    if not ui_blocks:
        return {"type": "event", "event": event.model_dump()}
    try:
        blocks = [b.model_dump() for b in ui_blocks(event.payload)]
    except ValidationError as e:
        logger.warning("no se pudieron construir UI blocks para %s: %s", event.type, e)
        return {"type": "event", "event": event.model_dump()}
    return {"type": "ui_blocks", "blocks": blocks}


async def stream_agent_events(
    agent: Any,
    user_input: str,
    session_id: str,
    *,
    trace_name: str = "chat-stream",
) -> AsyncIterator[dict]:
    """Stream de eventos tipados del agente para la UI.

    Yields dicts con `type` en {"phase", "ui_blocks", "event", "token", "done", "error"}:
    - phase: frase narrativa de progreso, mapeada desde las tool calls.
    - ui_blocks: bloques renderizables derivados del resultado de la ultima tool
      del turno que tiene UI asociada. Se emiten justo antes del texto final,
      para que el cliente pinte las tarjetas y despues reciba la narracion.
    - event: SemanticEvent sin renderer asociado (el cliente decide que hacer).
    - token: chunk de texto de la respuesta final.
    - done: fin del stream.
    - error: error inesperado durante el stream.
    """
    seen_phases: set[str] = set()
    seen_tool_results: set[str] = set()
    tool_ran = False
    final_phase_emitted = False
    collected: list[str] = []
    final_fallback: Optional[str] = None
    pending_ui: Optional[dict] = None

    await record_message(session_id, "user", user_input, trace_name=trace_name)

    def _emit_phase(text: Optional[str]) -> Optional[dict]:
        if not text or text in seen_phases:
            return None
        seen_phases.add(text)
        return {"type": "phase", "text": text}

    async def _flush_ui() -> Optional[dict]:
        """Entrega los UI blocks acumulados (los de la ultima tool con UI)."""
        nonlocal pending_ui
        frame, pending_ui = pending_ui, None
        if frame is None:
            return None
        if frame.get("type") == "ui_blocks":
            await record_message(
                session_id, "assistant", "", trace_name=trace_name, blocks=frame["blocks"]
            )
        return frame

    async with trace_request(trace_name, session_id=session_id, input=user_input) as span:
        try:
            async for mode, data in agent.astream(
                {"messages": [{"role": "user", "content": user_input}]},
                _run_config(session_id),
                stream_mode=["updates", "messages"],
            ):
                if mode == "updates":
                    for _node, payload in (data or {}).items():
                        messages = payload.get("messages", []) if isinstance(payload, dict) else []
                        for msg in messages:
                            _log_message(msg)
                            for tc in getattr(msg, "tool_calls", None) or []:
                                tool_ran = True
                                event = _emit_phase(phrase_for_tool(tc.get("name")))
                                if event is not None:
                                    yield event
                            if isinstance(msg, ToolMessage):
                                key = getattr(msg, "tool_call_id", None) or getattr(msg, "id", None)
                                if key is not None and key in seen_tool_results:
                                    continue
                                if key is not None:
                                    seen_tool_results.add(key)
                                semantic = event_for_tool_result(
                                    getattr(msg, "name", None), msg.content
                                )
                                if semantic is not None:
                                    pending_ui = _semantic_to_ui(semantic)
                            elif isinstance(msg, AIMessage) and not getattr(msg, "tool_calls", None):
                                # Fallback por si los chunks de "messages" no llegan.
                                content = getattr(msg, "content", "")
                                if isinstance(content, str) and content.strip():
                                    final_fallback = content
                elif mode == "messages":
                    chunk, _metadata = data
                    # Solo nos interesan chunks del LLM: los ToolMessage que
                    # vienen por este modo ya se procesaron en "updates".
                    if not isinstance(chunk, AIMessageChunk):
                        continue
                    if getattr(chunk, "tool_calls", None):
                        continue
                    content = getattr(chunk, "content", "")
                    if not isinstance(content, str) or not content:
                        continue
                    if tool_ran and not final_phase_emitted:
                        final_phase_emitted = True
                        event = _emit_phase(FINAL_PHRASE)
                        if event is not None:
                            yield event
                    ui_frame = await _flush_ui()
                    if ui_frame is not None:
                        yield ui_frame
                    collected.append(content)
                    yield {"type": "token", "text": content}
        except Exception as exc:
            logger.exception("stream_agent_events failed: %s", exc)
            yield {"type": "error", "text": "Ocurrio un error procesando tu solicitud."}
            return
        finally:
            output = "".join(collected) if collected else (final_fallback or "")
            if span is not None:
                span.update(output=output)
            if output:
                await record_message(session_id, "assistant", output, trace_name=trace_name)

    # Si el agente no emitio chunks por "messages" pero si dejo un AIMessage
    # final en "updates", lo mandamos entero como un token.
    if not collected and final_fallback and tool_ran and not final_phase_emitted:
        phrase_event = _emit_phase(FINAL_PHRASE)
        if phrase_event is not None:
            yield phrase_event

    ui_frame = await _flush_ui()
    if ui_frame is not None:
        yield ui_frame

    if not collected and final_fallback:
        yield {"type": "token", "text": final_fallback}

    yield {"type": "done"}
