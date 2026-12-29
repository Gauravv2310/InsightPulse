"""HTTP-level tests for dataset file intake and validation."""

import asyncio
import io
from collections.abc import Generator
from pathlib import Path
import shutil
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.dependencies import require_jwt_secret
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import Dataset, Review, User, Workspace  # register all mapped tables

TEST_SECRET = "test-only-secret-that-is-at-least-32-characters-long"


@pytest.fixture
def app_and_client() -> Generator[httpx.AsyncClient, None, None]:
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

    upload_dir = Path.cwd() / ".test-uploads" / uuid4().hex
    test_settings = Settings(jwt_secret_key=TEST_SECRET, upload_dir=upload_dir)
    application.dependency_overrides[get_db] = override_db
    application.dependency_overrides[require_jwt_secret] = lambda: test_settings
    application.dependency_overrides[get_settings] = lambda: test_settings
    transport = httpx.ASGITransport(app=application)
    client = asyncio.run(_new_client(transport))
    yield client
    asyncio.run(client.aclose())
    application.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()
    shutil.rmtree(upload_dir, ignore_errors=True)


async def _new_client(transport: httpx.ASGITransport) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def _register_and_workspace(client: httpx.AsyncClient, name: str) -> tuple[str, str]:
    email = f"{name}@example.com"
    password = "secure password 123"
    registered = await client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert registered.status_code == 201
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    token = login.json()["access_token"]
    workspace = await client.post(
        "/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"},
        json={"name": f"{name} workspace"},
    )
    assert workspace.status_code == 201
    return token, workspace.json()["id"]


def test_csv_upload_preview_mapping_and_import(app_and_client) -> None:
    client = app_and_client

    async def flow() -> None:
        token, workspace_id = await _register_and_workspace(client, "csv-user")
        headers = {"Authorization": f"Bearer {token}"}
        upload = await client.post(
            f"/api/v1/workspaces/{workspace_id}/datasets",
            headers=headers,
            files={"file": ("reviews.csv", b"comment,stars,date,product,language\nGreat service,5,2026-01-03,store,en\nLate delivery,2,2026-01-04,ship,en\n", "text/csv")},
        )
        assert upload.status_code == 201, upload.text
        body = upload.json()
        assert body["columns"] == ["comment", "stars", "date", "product", "language"]
        assert len(body["preview_rows"]) == 2
        assert body["suggested_mapping"]["review_text"] == "comment"
        dataset_id = body["dataset"]["id"]

        imported = await client.post(
            f"/api/v1/datasets/{dataset_id}/import", headers=headers,
            json={"review_text": "comment", "rating": "stars", "review_date": "date", "product_identifier": "product", "language": "language"},
        )
        assert imported.status_code == 200, imported.text
        assert imported.json()["imported_rows"] == 2
        assert (await client.get(f"/api/v1/workspaces/{workspace_id}/datasets", headers=headers)).json()[0]["row_count"] == 2
        duplicate_import = await client.post(
            f"/api/v1/datasets/{dataset_id}/import", headers=headers,
            json={"review_text": "comment"},
        )
        assert duplicate_import.status_code == 422

    asyncio.run(flow())


def test_xlsx_import_validation_is_all_or_nothing(app_and_client) -> None:
    client = app_and_client

    async def flow() -> None:
        token, workspace_id = await _register_and_workspace(client, "xlsx-user")
        headers = {"Authorization": f"Bearer {token}"}
        buffer = io.BytesIO()
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Review Text", "Rating"])
        sheet.append(["A good product", 5])
        sheet.append(["Invalid rating", 8])
        workbook.save(buffer)
        upload = await client.post(
            f"/api/v1/workspaces/{workspace_id}/datasets", headers=headers,
            files={"file": ("reviews.xlsx", buffer.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert upload.status_code == 201, upload.text
        dataset_id = upload.json()["dataset"]["id"]
        result = await client.post(
            f"/api/v1/datasets/{dataset_id}/import", headers=headers,
            json={"review_text": "Review Text", "rating": "Rating"},
        )
        assert result.status_code == 422
        assert result.json()["detail"]["errors"] == [
            {"row": 3, "field": "rating", "message": "Rating must be a number from 0 to 5"}
        ]
        listed = await client.get(f"/api/v1/workspaces/{workspace_id}/datasets", headers=headers)
        assert listed.json()[0]["row_count"] == 0

    asyncio.run(flow())


def test_other_user_cannot_preview_dataset_and_demo_is_labeled(app_and_client) -> None:
    client = app_and_client

    async def flow() -> None:
        owner_token, workspace_id = await _register_and_workspace(client, "dataset-owner")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        demo = await client.post(
            f"/api/v1/workspaces/{workspace_id}/datasets/demo", headers=owner_headers
        )
        assert demo.status_code == 201
        result = demo.json()
        assert "Synthetic demo" in result["dataset"]["name"]
        assert result["dataset"]["row_count"] == 8
        assert "not customer data" in result["notice"]
        duplicate_demo = await client.post(
            f"/api/v1/workspaces/{workspace_id}/datasets/demo", headers=owner_headers
        )
        assert duplicate_demo.status_code == 409

        other_token, _ = await _register_and_workspace(client, "dataset-other")
        other_headers = {"Authorization": f"Bearer {other_token}"}
        hidden = await client.get(
            f"/api/v1/datasets/{result['dataset']['id']}/preview", headers=other_headers
        )
        assert hidden.status_code == 404

        deleted = await client.delete(
            f"/api/v1/datasets/{result['dataset']['id']}", headers=owner_headers
        )
        assert deleted.status_code == 204
        listed = await client.get(f"/api/v1/workspaces/{workspace_id}/datasets", headers=owner_headers)
        assert listed.json() == []

        forbidden_delete = await client.delete(
            f"/api/v1/datasets/{result['dataset']['id']}", headers=other_headers
        )
        assert forbidden_delete.status_code == 404

    asyncio.run(flow())
