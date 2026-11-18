import hmac
import time
from typing import Optional

from fastapi import Header, HTTPException, Request, status

from core.config import config

# Intentos fallidos por IP: quien prueba keys tiene un tope. Los pedidos con la
# key correcta no cuentan. En memoria: la API corre en un solo proceso.
_FAILED_LIMIT = 20
_FAILED_WINDOW_SECONDS = 15 * 60
_failed_attempts: dict[str, tuple[int, float]] = {}


def client_ip(request: Request) -> str:
    """La IP real del cliente. Adelante está nginx (nginx/consus.conf), que manda
    X-Real-IP con la IP que vio; sin proxy, la de la conexión."""
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")


def is_valid_api_key(received: Optional[str]) -> bool:
    """Compara en tiempo constante: el tiempo de la comparación no revela cuántos
    caracteres de la key acertó quien prueba."""
    expected = config.api["key"]
    if not expected or not received:
        return False
    return hmac.compare_digest(received.encode(), expected.encode())


def _register_failure(ip: str) -> None:
    now = time.monotonic()
    count, reset_at = _failed_attempts.get(ip, (0, now + _FAILED_WINDOW_SECONDS))
    if reset_at <= now:
        count, reset_at = 0, now + _FAILED_WINDOW_SECONDS
    _failed_attempts[ip] = (count + 1, reset_at)
    if len(_failed_attempts) > 10000:
        for key, (_, until) in list(_failed_attempts.items()):
            if until <= now:
                del _failed_attempts[key]


def _is_blocked(ip: str) -> bool:
    count, reset_at = _failed_attempts.get(ip, (0, 0.0))
    return count >= _FAILED_LIMIT and reset_at > time.monotonic()


async def verify_api_key(
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> None:
    if not config.api["key"]:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="API_KEY not configured on server",
        )
    if is_valid_api_key(x_api_key):
        return
    ip = client_ip(request)
    if _is_blocked(ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many invalid API key attempts",
        )
    _register_failure(ip)
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid API key",
    )
