import io
import json
import logging
from typing import AsyncIterator, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from openai import AsyncOpenAI

from api.auth import verify_api_key
from api.schemas import ChatResponse
from core.config import config
from core.supervisor_run import run_supervisor, stream_supervisor_events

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


async def _resolve_input(text: Optional[str], audio: Optional[UploadFile]) -> str:
    if text and text.strip():
        return text.strip()
    if audio is not None:
        wav_bytes = await audio.read()
        if not wav_bytes:
            raise HTTPException(status_code=400, detail="Empty audio upload")
        buf = io.BytesIO(wav_bytes)
        buf.name = audio.filename or "audio.wav"
        response = await _client().audio.transcriptions.create(
            model="whisper-1",
            file=buf,
            language="es",
        )
        transcript = (response.text or "").strip()
        if not transcript:
            raise HTTPException(status_code=400, detail="Could not transcribe audio")
        logger.info("API transcribed audio: %s", transcript)
        return transcript
    raise HTTPException(status_code=400, detail="Provide either 'text' or 'audio'")


@router.post("", response_model=ChatResponse)
async def chat(
    request: Request,
    text: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None),
    session_id: str = Form("api"),
):
    user_input = await _resolve_input(text, audio)
    supervisor = request.app.state.supervisor

    print("USER INPUT:", user_input)

    _, final_text = await run_supervisor(supervisor, user_input, session_id, trace_name="chat")
    return ChatResponse(response=final_text, session_id=session_id)


def _sse(event: dict) -> str:
    """Format a dict event as a single SSE frame: `event: <type>\\ndata: <json>\\n\\n`."""
    event_type = event.get("type", "message")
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
    supervisor = request.app.state.supervisor

    events = stream_supervisor_events(
        supervisor, user_input, session_id, trace_name="chat-stream"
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
