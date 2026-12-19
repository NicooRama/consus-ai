from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class ChatResponse(BaseModel):
    response: str
    session_id: str


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1)
    # 16000 matches the ESP32 panel's mic/speaker I2S bus; 24000 is OpenAI's native rate.
    sample_rate: Literal[16000, 24000] = 16000
    voice: Optional[str] = None
    speed: Optional[float] = Field(None, ge=0.5, le=2.0)


class ChatMessage(BaseModel):
    session_id: str
    role: str
    content: str
    trace_name: str
    created_at: datetime
    blocks: Optional[List[dict]] = None


class SessionSummary(BaseModel):
    session_id: str
    title: str
    last_message_at: datetime
    message_count: int


class SessionListResponse(BaseModel):
    sessions: List[SessionSummary]


class SessionDetailResponse(BaseModel):
    session_id: str
    title: str
    messages: List[ChatMessage]


class SessionDeleteResponse(BaseModel):
    session_id: str
    deleted_messages: int
    checkpoint_cleared: bool
