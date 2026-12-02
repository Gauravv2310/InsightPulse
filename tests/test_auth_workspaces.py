"""HTTP tests for authentication and owner-scoped workspaces."""

import asyncio
from collections.abc import Generator

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.dependencies import require_jwt_secret
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import Dataset, Review, User, Workspace  # register every mapped table

TEST_SECRET = "test-only-secret-that-is-at-least-32-characters-long"


@pytest.fixture
def app_and_client() -> Generator[tuple[FastAPI, httpx.AsyncClient], None, None]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    application = create_app()

    def override_db() -> Generator[Session, None, None]:
        with Session(engine, expire_on_commit=False) as session:
            yield session

    application.dependency_overrides[get_db] = override_db
    application.dependency_overrides[require_jwt_secret] = lambda: Settings(
        jwt_secret_key=TEST_SECRET
    )
    transport = httpx.ASGITransport(app=application)

    async def create_client() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=transport, base_url="http://test")

    client = asyncio.run(create_client())
    yield application, client
    asyncio.run(client.aclose())
    application.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_register_login_and_me_never_exposes_password_hash(app_and_client) -> None:
    _, client = app_and_client

    async def flow() -> None:
        registered = await client.post(
            "/api/v1/auth/register",
            json={"name": "  Ada Lovelace ", "email": "ADA@example.com", "password": "a long secure password"},
        )
        assert registered.status_code == 201
        assert registered.json()["name"] == "Ada Lovelace"
        assert registered.json()["email"] == "ada@example.com"
        assert "password_hash" not in registered.json()

        duplicate = await client.post(
            "/api/v1/auth/register",
            json={"name": "Ada", "email": "ada@example.com", "password": "a long secure password"},
        )
        assert duplicate.status_code == 409

        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "ADA@example.com", "password": "a long secure password"},
        )
        assert login.status_code == 200
        token_data = login.json()
        assert token_data["token_type"] == "bearer"
        assert token_data["expires_in"] == 1800

        me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_data['access_token']}"})
        assert me.status_code == 200
        assert me.json()["email"] == "ada@example.com"
        assert "password_hash" not in me.json()

        wrong_password = await client.post(
            "/api/v1/auth/login", json={"email": "ada@example.com", "password": "wrong password"}
        )
        unknown_email = await client.post(
            "/api/v1/auth/login", json={"email": "missing@example.com", "password": "wrong password"}
        )
        assert wrong_password.status_code == unknown_email.status_code == 401
        assert wrong_password.json() == unknown_email.json()

    asyncio.run(flow())


def test_invalid_tokens_are_rejected(app_and_client) -> None:
    _, client = app_and_client

    async def flow() -> None:
        for authorization in (None, "Bearer broken.token.value"):
            headers = {} if authorization is None else {"Authorization": authorization}
            response = await client.get("/api/v1/auth/me", headers=headers)
            assert response.status_code == 401

    asyncio.run(flow())


def test_workspace_crud_is_scoped_to_authenticated_owner(app_and_client) -> None:
    _, client = app_and_client

    async def flow() -> None:
        tokens: list[str] = []
        for person in ("owner", "other"):
            await client.post(
                "/api/v1/auth/register",
                json={"name": person, "email": f"{person}@example.com", "password": "secure password 123"},
            )
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": f"{person}@example.com", "password": "secure password 123"},
            )
            tokens.append(login.json()["access_token"])
        owner_headers = {"Authorization": f"Bearer {tokens[0]}"}
        other_headers = {"Authorization": f"Bearer {tokens[1]}"}

        created = await client.post(
            "/api/v1/workspaces", headers=owner_headers,
            json={"name": "Customer reviews", "description": "April feedback"},
        )
        assert created.status_code == 201
        workspace_id = created.json()["id"]
        listed = await client.get("/api/v1/workspaces", headers=owner_headers)
        assert len(listed.json()) == 1

        for method, kwargs in (
            (client.get, {}),
            (client.patch, {"json": {"name": "Stolen"}}),
            (client.delete, {}),
        ):
            response = await method(f"/api/v1/workspaces/{workspace_id}", headers=other_headers, **kwargs)
            assert response.status_code == 404

        updated = await client.patch(
            f"/api/v1/workspaces/{workspace_id}", headers=owner_headers,
            json={"name": "Updated reviews"},
        )
        assert updated.status_code == 200
        assert updated.json()["name"] == "Updated reviews"
        deleted = await client.delete(f"/api/v1/workspaces/{workspace_id}", headers=owner_headers)
        assert deleted.status_code == 204
        assert (await client.get("/api/v1/workspaces", headers=owner_headers)).json() == []

    asyncio.run(flow())
