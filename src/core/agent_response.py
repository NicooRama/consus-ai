from typing import Any, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class AgentError(BaseModel):
    code: str = Field(description="Machine-readable error code (e.g. 'not_found', 'backend_unreachable').")
    message: str = Field(description="Human-readable explanation of what went wrong.")


class AgentResponse(BaseModel):
    """Standard response shape for worker agents.

    The supervisor reads this to decide what to show the user and whether to
    retry, escalate, or delegate further.
    """

    status: Literal["success", "error", "needs_clarification"] = Field(
        description=(
            "success: operation completed; "
            "error: operation failed; "
            "needs_clarification: missing input from the user."
        ),
    )
    result: Optional[Any] = Field(
        default=None,
        description=(
            "Domain payload — the raw output of the tools that ran "
            "(list, dict, number, string). null if there is no payload."
        ),
    )
    markdown_response: Optional[str] = Field(
        default=None,
        description="Markdown response to be displayed to the user.",
    )
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="How confident the agent is in the response, 0.0–1.0.",
    )
    next_action: str = Field(
        default="done",
        description="done | escalate | retry | delegate:<agent_name>",
    )
    errors: List[AgentError] = Field(
        default_factory=list,
        description="Empty when status != 'error'; otherwise the structured error list.",
    )

    @field_validator("errors", mode="before")
    @classmethod
    def _coerce_errors(cls, v):
        return [] if v is None else v
