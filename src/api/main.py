import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from typing import Optional

from fastapi import FastAPI, Header, Request
from fastapi.middleware.cors import CORSMiddleware

from api.auth import is_valid_api_key
from api.routes import router as chat_router
from assistant.agent import build_agent
from core import mcp
from core.cache import check_redis
from core.checkpointer import build_checkpointer
from core.config import config
from core.langfuse_client import flush as langfuse_flush, startup_check as langfuse_startup_check
from core.mongo import check_mongo, close_mongo

logger = logging.getLogger("consus-ai")


def _setup_logging() -> None:
    log_path = Path(__file__).resolve().parents[2] / "logs" / "consus.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_path, mode="a", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    _setup_logging()
    logger.info("API starting — checking Redis cache...")
    redis_alive = await check_redis()
    app.state.redis_alive = redis_alive
    if redis_alive:
        logger.info("Redis cache online")
    elif config.redis["url"]:
        logger.warning("Redis configured but unreachable — running without cache")
    logger.info("Checking MongoDB...")
    mongo_alive = await check_mongo()
    app.state.mongo_alive = mongo_alive
    if mongo_alive:
        logger.info("MongoDB online")
    elif config.mongo["url"]:
        logger.warning("MongoDB configured but unreachable — running without persistence")
    langfuse_status = langfuse_startup_check()
    logger.info("Langfuse: %s", langfuse_status)
    logger.info("Building agent (loading MCP tools)...")
    checkpointer, mongo_checkpoint_client = build_checkpointer()
    app.state.mongo_checkpoint_client = mongo_checkpoint_client
    app.state.agent = await build_agent(checkpointer=checkpointer)
    logger.info("API ready")
    yield
    logger.info("API shutting down")
    langfuse_flush()
    await close_mongo()
    if mongo_checkpoint_client is not None:
        try:
            mongo_checkpoint_client.close()
        except Exception as e:
            logger.warning("Mongo checkpoint client close failed: %s", e)


app = FastAPI(
    title="Consus AI",
    version="0.1.0",
    lifespan=lifespan,
    root_path=config.api["base_path"],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)



@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Headers de seguridad: es una API JSON, nada de lo que devuelve se ejecuta ni se embebe."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    return response


app.include_router(chat_router)


@app.get("/health")
async def health(
    request: Request,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> dict:
    # MCP servers reachability
    mcp_status = await mcp.ping()

    openai_configured = bool(config.openai_api_key)
    agent_loaded = (
        hasattr(request.app.state, "agent") and request.app.state.agent is not None
    )
    server_api_key_configured = bool(config.api["key"])

    # Redis is optional; report status but don't include in critical_ok.
    if not config.redis["url"]:
        redis_status = "disabled"
    else:
        redis_status = "alive" if await check_redis() else "unreachable"

    # Mongo is optional; same treatment as Redis.
    if not config.mongo["url"]:
        mongo_status = "disabled"
    else:
        mongo_status = "alive" if await check_mongo() else "unreachable"

    # Sin ningún MCP configurado el agente arranca igual pero se queda sin
    # capacidades: eso NO es un deploy sano.
    critical_ok = (
        openai_configured
        and agent_loaded
        and server_api_key_configured
        and bool(mcp_status)
        and all(mcp_status.values())
    )

    overall = "ok" if critical_ok else "degraded"
    # /health es público (lo usa el healthcheck de Docker). Antes decía si la key
    # que mandaste era válida: servía para adivinarla probando. Ahora, sin una key
    # válida solo se ve el estado; el detalle de la infraestructura, con la key.
    if not is_valid_api_key(x_api_key):
        return {"status": overall}

    return {
        "status": overall,
        "checks": {
            "server_api_key_configured": server_api_key_configured,
            "openai_api_key_configured": openai_configured,
            "agent_loaded": agent_loaded,
            "mcp_servers": {
                name: "alive" if alive else "unreachable"
                for name, alive in mcp_status.items()
            }
            or "none_configured",
            "redis_cache": redis_status,
            "mongo": mongo_status,
        },
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host=config.api["host"],
        port=config.api["port"],
        root_path=config.api["base_path"],
    )
