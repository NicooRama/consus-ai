"""Shared helpers to invoke the supervisor agent with Langfuse tracing.

All entry points (HTTP API, CLI, voice) go through here so trace/session wiring
lives in exactly one place. Each call to `run_supervisor` / `stream_supervisor`
opens one Langfuse trace and tags it with the given `session_id`.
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
from core.phase_messages import FINAL_PHRASE, phrase_for_handoff, phrase_for_tool
from poke_collection.ui import poke_collection_ui_blocks
from power_sandwiches.ui import power_sandwiches_ui_blocks
from stockear.ui import stockear_ui_blocks

logger = logging.getLogger("consus-ai")

agents_ui_blocks = power_sandwiches_ui_blocks | stockear_ui_blocks | poke_collection_ui_blocks

def _run_config(session_id: str) -> dict:
    return {
        "configurable": {"thread_id": session_id},
        "recursion_limit": config.agent["recursion_limit"],
    }


async def _stream_updates(supervisor: Any, user_input: str, run_config: dict) -> Optional[Any]:
    """Drive supervisor.astream(stream_mode='updates') and log each step. Returns the final message."""
    final_message = None
    async for update in supervisor.astream(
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


async def run_supervisor(
    supervisor: Any,
    user_input: str,
    session_id: str,
    *,
    trace_name: str = "chat",
) -> Tuple[Optional[Any], str]:
    """Invoke the supervisor inside a single Langfuse trace.

    Returns `(final_message, text)`. `final_message` is the last LangChain message
    object (useful for printing); `text` is its `.content` as a plain string.
    """
    await record_message(session_id, "user", user_input, trace_name=trace_name)
    async with trace_request(trace_name, session_id=session_id, input=user_input) as span:
        final_message = await _stream_updates(supervisor, user_input, _run_config(session_id))
        text = getattr(final_message, "content", "") if final_message else ""
        if span is not None:
            span.update(output=text)
    if text:
        await record_message(session_id, "assistant", text, trace_name=trace_name)
    return final_message, text


async def stream_supervisor(
    supervisor: Any,
    user_input: str,
    session_id: str,
    *,
    trace_name: str = "chat-stream",
) -> AsyncIterator[str]:
    """Stream supervisor output chunks inside a single Langfuse trace."""
    await record_message(session_id, "user", user_input, trace_name=trace_name)
    async with trace_request(trace_name, session_id=session_id, input=user_input) as span:
        collected: list[str] = []
        async for chunk, metadata in supervisor.astream(
            {"messages": [{"role": "user", "content": user_input}]},
            _run_config(session_id),
            stream_mode="messages",
        ):
            node = (metadata or {}).get("langgraph_node", "")
            if node != "supervisor":
                continue
            content = getattr(chunk, "content", "")
            if not content:
                continue
            if getattr(chunk, "tool_calls", None):
                continue
            collected.append(content)
            yield content
        output = "".join(collected)
        if span is not None:
            span.update(output=output)
        if output:
            await record_message(session_id, "assistant", output, trace_name=trace_name)


async def stream_supervisor_events(
    supervisor: Any,
    user_input: str,
    session_id: str,
    *,
    trace_name: str = "chat-stream",
) -> AsyncIterator[dict]:
    """Stream eventos tipados del supervisor para la UI.

    Yields dicts con `type` en {"phase", "token", "event", "done", "error"}:
    - phase: frase narrativa de progreso (mapeada desde handoffs/tools).
    - token: chunk de texto de la respuesta final del supervisor.
    - event: SemanticEvent emitido por una tool de un sub-agente, inline a
      medida que ocurre. El frontend puede renderizar UI blocks reactivos.
    - done: fin del stream.
    - error: error inesperado durante el stream.
    """
    seen_phases: set[str] = set()
    seen_event_keys: set[str] = set()
    seen_subagents: set[str] = set()
    handoff_emitted = False
    final_phase_emitted = False
    collected: list[str] = []
    final_fallback: Optional[str] = None

    await record_message(session_id, "user", user_input, trace_name=trace_name)

    def _emit_phase(text: Optional[str]) -> Optional[dict]:
        if not text or text in seen_phases:
            return None
        seen_phases.add(text)
        return {"type": "phase", "text": text}

    def _semantic_to_ui(event: SemanticEvent) -> dict:
        """Convierte un SemanticEvent en un UI block."""
        print(event)
        ui_blocks = agents_ui_blocks.get(event.type)
        if not ui_blocks:
            return {"type": "event", "event": event.model_dump()}
        
        blocks = [b.model_dump() for b in ui_blocks(event.payload)]
        return {"type": "ui_blocks", "blocks": blocks}        


    def _try_parse_semantic_event(msg: Any) -> Optional[dict]:
        """Si un ToolMessage trae un SemanticEvent JSON-serializado, devuelve
        el frame SSE listo para yield. Dedup por tool_call_id."""
        if not isinstance(msg, ToolMessage):
            return None
        key = getattr(msg, "tool_call_id", None) or getattr(msg, "id", None)
        if key is None or key in seen_event_keys:
            return None
        content = getattr(msg, "content", "")
        if not isinstance(content, str) or not content.lstrip().startswith("{"):
            return None
        try:
            event = SemanticEvent.model_validate_json(content)
        except ValidationError:
            return None
        seen_event_keys.add(key)
        return _semantic_to_ui(event)

    def _subagent_from_namespace(namespace: tuple) -> Optional[str]:
        """Extrae el nombre del sub-agente del namespace de LangGraph.
        Subgraphs emiten namespaces tipo ("poke_collection:<uuid>",) /
        ("stockear:<uuid>",). Top-level supervisor emite ().
        """
        if not namespace:
            return None
        head = namespace[0]
        if not isinstance(head, str):
            return None
        return head.split(":", 1)[0]

    async with trace_request(trace_name, session_id=session_id, input=user_input) as span:
        try:
            async for namespace, mode, data in supervisor.astream(
                {"messages": [{"role": "user", "content": user_input}]},
                _run_config(session_id),
                stream_mode=["updates", "messages"],
                subgraphs=True,
            ):
                subagent = _subagent_from_namespace(namespace)
                # El handoff phrase se emite cuando el sub-agente realmente
                # arranca (su namespace aparece en el stream), no cuando el
                # supervisor declara el tool_call. Esto evita frases fantasma
                # si el LLM dispara transfers en paralelo o se equivoca de
                # agente y langgraph no llega a ejecutarlos.
                if subagent is not None and subagent not in seen_subagents:
                    seen_subagents.add(subagent)
                    handoff_phrase = phrase_for_handoff(f"transfer_to_{subagent}")
                    if handoff_phrase:
                        handoff_emitted = True
                        event = _emit_phase(handoff_phrase)
                        if event is not None:
                            yield event
                if mode == "updates":
                    for _node, payload in (data or {}).items():
                        messages = payload.get("messages", []) if isinstance(payload, dict) else []
                        for msg in messages:
                            if subagent is not None:
                                for tc in getattr(msg, "tool_calls", None) or []:
                                    phrase = phrase_for_tool(subagent, tc.get("name"))
                                    event = _emit_phase(phrase)
                                    if event is not None:
                                        yield event
                                semantic_event = _try_parse_semantic_event(msg)
                                if semantic_event is not None:
                                    if semantic_event.get("type") == "ui_blocks":
                                        await record_message(
                                            session_id,
                                            "assistant",
                                            "",
                                            trace_name=trace_name,
                                            blocks=semantic_event["blocks"],
                                        )
                                    yield semantic_event
                            # Capturar el AIMessage final del supervisor como
                            # fallback por si los chunks "messages" no llegan.
                            if (
                                subagent is None
                                and isinstance(msg, AIMessage)
                                and not getattr(msg, "tool_calls", None)
                            ):
                                content = getattr(msg, "content", "")
                                if isinstance(content, str) and content.strip():
                                    final_fallback = content
                elif mode == "messages":
                    if subagent is not None:
                        continue
                    chunk, _metadata = data
                    # Solo nos interesan chunks del LLM (AIMessageChunk).
                    # Otros (ToolMessage como "Successfully transferred back
                    # to supervisor") deben ignorarse aunque vengan top-level.
                    if not isinstance(chunk, AIMessageChunk):
                        continue
                    if getattr(chunk, "tool_calls", None):
                        continue
                    content = getattr(chunk, "content", "")
                    if not isinstance(content, str) or not content:
                        continue
                    if handoff_emitted and not final_phase_emitted:
                        final_phase_emitted = True
                        event = _emit_phase(FINAL_PHRASE)
                        if event is not None:
                            yield event
                    collected.append(content)
                    yield {"type": "token", "text": content}
        except Exception as exc:
            logger.exception("stream_supervisor_events failed: %s", exc)
            yield {"type": "error", "text": "Ocurrió un error procesando tu solicitud."}
            return
        finally:
            output = "".join(collected) if collected else (final_fallback or "")
            if span is not None:
                span.update(output=output)
            if output:
                await record_message(
                    session_id, "assistant", output, trace_name=trace_name
                )

    # Si el supervisor no emitió chunks por "messages" pero sí dejó un
    # AIMessage final en "updates", lo mandamos entero como un token.
    if not collected and final_fallback:
        if handoff_emitted and not final_phase_emitted:
            phrase_event = _emit_phase(FINAL_PHRASE)
            if phrase_event is not None:
                yield phrase_event
        yield {"type": "token", "text": final_fallback}

    yield {"type": "done"}
