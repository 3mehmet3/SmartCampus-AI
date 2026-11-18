"""GET /api/v1/health against the real test database."""

import httpx

from app.core.db import dispose_engine
from app.main import app


async def test_health_returns_db_ok():
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/health")
    finally:
        await dispose_engine()

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}
