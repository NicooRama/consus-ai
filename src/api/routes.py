import io
import json
import logging
from typing import AsyncIterator, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from openai import AsyncOpenAI

from api.auth import verify_api_key
from api.schemas import (
    ChatResponse,
    SessionDeleteResponse,
    SessionDetailResponse,
    SessionListResponse,
    SessionSummary,
)
from core.chat_history import delete_session, get_history, list_sessions
from core.config import config
from core.agent_run import run_agent, stream_agent_events

logger = logging.getLogger("consus-ai")

router = APIRouter(
    prefix="/chat",
    tags=["chat"],
    dependencies=[Depends(verify_api_key)],
)

_openai_client: Optional[AsyncOpenAI] = None


def _client() -> AsyncOpenAI:
    global _openai_client
    if _openai_client is None:
        _openai_client = AsyncOpenAI(api_key=config.openai_api_key)
    return _openai_client


# Handed silence, Whisper does not return nothing — it invents speech. The phantom
# lines come from its subtitle-heavy training data ("Subtítulos realizados por…",
# "Gracias por ver el video"), and the agent then answers that instead of the user.
#
# The reliable gate is Whisper's own per-segment confidence, using the same thresholds
# the model applies internally. The phrase list is only a second net for the cases that
# slip through with deceptively high confidence.
_SILENCE_NO_SPEECH_PROB = 0.6
_SILENCE_AVG_LOGPROB = -0.6

_HALLUCINATION_SNIPPETS = (
    "subtitulos realizados por",
    "subtitulos por la comunidad",
    "amaraorg",
    "gracias por ver el video",
    "suscribete al canal",
    "no olvides suscribirte",
)


def _segment_value(segment, field: str, default: float) -> float:
    """Reads a field off a Whisper segment, which may be a model or a plain dict."""
    value = (
        segment.get(field)
        if isinstance(segment, dict)
        else getattr(segment, field, None)
    )
    return default if value is None else float(value)


def _is_silent_segment(segment) -> bool:
    """Whisper's own rule: no confidence in speech AND low token probability."""
    return (
        _segment_value(segment, "no_speech_prob", 0.0) > _SILENCE_NO_SPEECH_PROB
        and _segment_value(segment, "avg_logprob", 0.0) < _SILENCE_AVG_LOGPROB
    )


def _looks_hallucinated(text: str, segments) -> bool:
    if not text:
        return True
    if segments and all(_is_silent_segment(s) for s in segments):
        return True
    normalized = "".join(c for c in text.lower() if c.isalnum() or c.isspace())
    normalized = " ".join(normalized.split())
    return any(snippet in normalized for snippet in _HALLUCINATION_SNIPPETS)


async def _transcribe(audio: UploadFile) -> str:
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio upload")

    buf = io.BytesIO(audio_bytes)
    buf.name = audio.filename or "audio.wav"
    response = await _client().audio.transcriptions.create(
        model="whisper-1",
        file=buf,
        language="es",
        # verbose_json is what exposes per-segment no_speech_prob / avg_logprob.
        response_format="verbose_json",
        temperature=0,
    )

    transcript = (response.text or "").strip()
    segments = getattr(response, "segments", None) or []
    if _looks_hallucinated(transcript, segments):
        logger.info("API discarded silent/hallucinated audio: %r", transcript)
        raise HTTPException(status_code=422, detail="No se detectó voz en el audio")

    logger.info("API transcribed audio: %s", transcript)
    return transcript


async def _resolve_input(text: Optional[str], audio: Optional[UploadFile]) -> str:
    if text and text.strip():
        return text.strip()
    if audio is not None:
        return await _transcribe(audio)
    raise HTTPException(status_code=400, detail="Provide either 'text' or 'audio'")


@router.post("", response_model=ChatResponse)
async def chat(
    request: Request,
    text: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None),
    session_id: str = Form("api"),
):
    user_input = await _resolve_input(text, audio)
    agent = request.app.state.agent

    print("USER INPUT:", user_input)

    _, final_text = await run_agent(agent, user_input, session_id, trace_name="chat")
    return ChatResponse(response=final_text, session_id=session_id)


def _sse(event: dict) -> str:
    """Format a dict event as a single SSE frame: `event: <type>\\ndata: <json>\\n\\n`."""
    event_type = event.get("type", "message")
    print(event)
    payload = {k: v for k, v in event.items() if k != "type"}
    data = json.dumps(payload, ensure_ascii=False)
    return f"event: {event_type}\ndata: {data}\n\n"


async def _sse_stream(events: AsyncIterator[dict]) -> AsyncIterator[str]:
    async for event in events:
        yield _sse(event)


@router.post("/stream")
async def chat_stream(
    request: Request,
    text: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None),
    session_id: str = Form("api"),
):
    user_input = await _resolve_input(text, audio)
    agent = request.app.state.agent

    events = stream_agent_events(
        agent, user_input, session_id, trace_name="chat-stream"
    )
    return StreamingResponse(
        _sse_stream(events),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sessions", response_model=SessionListResponse)
async def get_sessions():
    sessions = await list_sessions()
    return SessionListResponse(sessions=[SessionSummary(**s) for s in sessions])


@router.get("/sessions/{session_id}", response_model=SessionDetailResponse)
async def get_session_detail(session_id: str):
    messages = await get_history(session_id)
    if not messages:
        raise HTTPException(status_code=404, detail="Session not found")
    title = next(
        (m["content"] for m in messages if m.get("role") == "user"),
        session_id,
    )
    return SessionDetailResponse(
        session_id=session_id,
        title=title,
        messages=messages,
    )


@router.delete("/sessions/{session_id}", response_model=SessionDeleteResponse)
async def remove_session(request: Request, session_id: str):
    deleted = await delete_session(session_id)
    checkpoint_cleared = False
    agent = getattr(request.app.state, "agent", None)
    checkpointer = getattr(agent, "checkpointer", None)
    if checkpointer is not None and hasattr(checkpointer, "adelete_thread"):
        try:
            await checkpointer.adelete_thread(session_id)
            checkpoint_cleared = True
        except Exception as e:
            logger.warning("checkpoint delete failed (session=%s): %s", session_id, e)
    if deleted == 0 and not checkpoint_cleared:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionDeleteResponse(
        session_id=session_id,
        deleted_messages=deleted,
        checkpoint_cleared=checkpoint_cleared,
    )
