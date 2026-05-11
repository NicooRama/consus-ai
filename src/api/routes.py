import io
import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from openai import AsyncOpenAI

from api.auth import verify_api_key
from api.schemas import ChatResponse
from core.config import config
from core.langfuse_client import trace_request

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

    async with trace_request("chat", session_id=session_id, input=user_input) as span:
        result = await supervisor.ainvoke(
            {"messages": [{"role": "user", "content": user_input}]},
            {"configurable": {"thread_id": session_id}, "recursion_limit": config.agent["recursion_limit"]},
        )
        messages = result.get("messages", []) if isinstance(result, dict) else []
        final_text = getattr(messages[-1], "content", "") if messages else ""
        if span is not None:
            span.update(output=final_text)

    return ChatResponse(response=final_text, session_id=session_id)


@router.post("/stream")
async def chat_stream(
    request: Request,
    text: Optional[str] = Form(None),
    audio: Optional[UploadFile] = File(None),
    session_id: str = Form("api"),
):
    user_input = await _resolve_input(text, audio)
    supervisor = request.app.state.supervisor

    async def generate():
        async with trace_request("chat-stream", session_id=session_id, input=user_input) as span:
            collected: list[str] = []
            async for chunk, metadata in supervisor.astream(
                {"messages": [{"role": "user", "content": user_input}]},
                {"configurable": {"thread_id": session_id}, "recursion_limit": config.agent["recursion_limit"]},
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
            if span is not None:
                span.update(output="".join(collected))

    return StreamingResponse(generate(), media_type="text/markdown; charset=utf-8")
