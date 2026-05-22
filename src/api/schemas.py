from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class ChatResponse(BaseModel):
    response: str
    session_id: str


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
