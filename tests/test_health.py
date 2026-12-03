import asyncio

import httpx
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import create_app
from main import app


def test_health_endpoint_reports_api_status() -> None:
    async def request_health() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            return await client.get("/api/v1/health")

    response = asyncio.run(request_health())

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_local_frontend_origin_passes_cors_preflight() -> None:
    async def request_preflight() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            return await client.options(
                "/api/v1/auth/login",
                headers={
                    "Origin": "http://127.0.0.1:5173",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )

    response = asyncio.run(request_preflight())

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_readiness_endpoint_checks_database_connection() -> None:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    application = create_app()

    def override_db():
        with Session(engine) as session:
            yield session

    application.dependency_overrides[get_db] = override_db

    async def request_readiness() -> httpx.Response:
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/api/v1/health/ready")

    try:
        response = asyncio.run(request_readiness())
        assert response.status_code == 200
        assert response.json() == {"status": "ready", "database": "ok"}
    finally:
        application.dependency_overrides.clear()
        engine.dispose()


def test_readiness_endpoint_returns_503_when_database_is_unavailable() -> None:
    application = create_app()

    class UnavailableSession:
        def execute(self, statement):
            raise SQLAlchemyError("database unavailable")

    def override_db():
        yield UnavailableSession()

    application.dependency_overrides[get_db] = override_db

    async def request_readiness() -> httpx.Response:
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/api/v1/health/ready")

    try:
        response = asyncio.run(request_readiness())
        assert response.status_code == 503
        assert response.json() == {"detail": "Database is unavailable"}
    finally:
        application.dependency_overrides.clear()
