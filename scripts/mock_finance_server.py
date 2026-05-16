"""Mock finance / VELC server for development.

Mimics the consus-automation backend so the finance agent can be exercised
end-to-end without running the real Express server. Mounts the same routes
the real server exposes under `/consus-automation/api/...`.

Run:
    python scripts/mock_finance_server.py

Then point the agent at it via .env:
    FINANCE_API_BASE_URL=http://localhost:9635/consus-automation
    FINANCE_API_KEY=mock-key
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Literal, Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger("mock-finance")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

app = FastAPI(title="Mock Finance (VELC) Server")


ReceiveType = Literal[
    "payo_usd",
    "usdt",
    "wise",
    "international_transfer",
    "cash_usd",
    "cash_eur",
    "cash_ars",
    "cash_reals",
    "transfer_ars",
]


class VelcRequestBody(BaseModel):
    receiveAmount: float
    receiveType: ReceiveType
    name: str
    mail: str
    phone: str = Field(min_length=10, max_length=10)
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    submit: bool


class VelcResponseBody(BaseModel):
    success: bool
    message: Optional[str] = None
    confirmationUrl: Optional[str] = None


@app.get("/consus-automation/api/health")
async def health():
    return {"status": "UP"}


@app.post("/consus-automation/api/velc/request", response_model=VelcResponseBody)
async def create_velc_request(
    body: VelcRequestBody,
    x_api_key: Optional[str] = Header(default=None, alias="x-api-key"),
    authorization: Optional[str] = Header(default=None),
):
    if not x_api_key and not authorization:
        raise HTTPException(status_code=401, detail="Missing x-api-key or Authorization header")

    logger.info(
        "VELC request received at %s | submit=%s | payload=%s",
        datetime.now().isoformat(timespec="seconds"),
        body.submit,
        body.model_dump(),
    )

    if body.name.lower() == "fail":
        return VelcResponseBody(success=False, message="Mock failure triggered by name='fail'.")

    return VelcResponseBody(
        success=True,
        message=(
            f"Mock OK — pedido {'enviado a VELC' if body.submit else 'preparado (submit=false)'}: "
            f"{body.receiveAmount} → {body.receiveType} a las {body.time} para {body.name}."
        ),
        confirmationUrl="https://velcfinanzas.com/mock-confirmation/abc123",
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=9635)
