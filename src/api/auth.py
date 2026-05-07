from fastapi import Header, HTTPException, status

from core.config import config


async def verify_api_key(x_api_key: str = Header(..., alias="X-API-Key")) -> None:
    if not config.api["key"]:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="API_KEY not configured on server",
        )
    if x_api_key != config.api["key"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
