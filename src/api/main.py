import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router as chat_router
from core.config import config
from supervisor.agent import supervisor_agent

logger = logging.getLogger("consus-ai")


def _setup_logging() -> None:
    log_path = Path(__file__).resolve().parents[2] / "logs" / "consus.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_path, mode="a", encoding="utf-8")],
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    _setup_logging()
    logger.info("API starting — building supervisor agent...")
    app.state.supervisor = await supervisor_agent(response_mode="markdown")
    logger.info("API ready")
    yield
    logger.info("API shutting down")


app = FastAPI(title="Consus AI", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

app.include_router(chat_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host=config.api["host"],
        port=config.api["port"],
    )
