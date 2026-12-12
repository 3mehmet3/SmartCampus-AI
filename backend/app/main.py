"""IoT ve Yapay Zekâ Tabanlı Akıllı Bina Enerji Yönetim Sistemi: backend entry point."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.v1 import advisor, health, ingest, maket, status
from app.api.v1.maket import get_bridge
from app.core.config import get_settings
from app.core.db import dispose_engine
from app.services.maket import start_polling, stop_polling


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()  # fail fast with a clear message if DATABASE_URL is missing
    poller = start_polling(get_bridge(), settings.maket_poll_seconds)
    yield
    await stop_polling(poller)
    await dispose_engine()


TITLE = "IoT ve Yapay Zekâ Tabanlı Akıllı Bina Enerji Yönetim Sistemi"
app = FastAPI(title=TITLE, version="0.1.0", lifespan=lifespan)
app.include_router(health.router, prefix="/api/v1")
app.include_router(ingest.router, prefix="/api/v1")
app.include_router(status.router, prefix="/api/v1")
app.include_router(advisor.router, prefix="/api/v1")
app.include_router(maket.router, prefix="/api/v1")
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="dashboard")
