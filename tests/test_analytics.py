"""Tests for workspace analytics and review exploration."""

import asyncio
from collections.abc import Generator
from pathlib import Path
import shutil
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.dependencies import require_jwt_secret
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import Dataset, Review, User, Workspace  # register mapped tables

TEST_SECRET = "test-only-secret-that-is-at-least-32-characters-long"


@pytest.fixture
def client() -> Generator[httpx.AsyncClient, None, None]:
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
    test_client = asyncio.run(_new_client(transport))
    yield test_client
    asyncio.run(test_client.aclose())
    application.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()
    shutil.rmtree(upload_dir, ignore_errors=True)


async def _new_client(transport: httpx.ASGITransport) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def _account_workspace(client: httpx.AsyncClient, suffix: str) -> tuple[str, str]:
    email = f"{suffix}@example.com"
    password = "secure password 123"
    await client.post(
        "/api/v1/auth/register",
        json={"name": suffix, "email": email, "password": password},
    )
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    token = login.json()["access_token"]
    workspace = await client.post(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": f"{suffix} feedback"},
    )
    return token, workspace.json()["id"]


async def _prepare_analyzed_workspace(client: httpx.AsyncClient) -> tuple[str, str, str]:
    token, workspace_id = await _account_workspace(client, "analytics-owner")
    headers = {"Authorization": f"Bearer {token}"}
    csv_data = (
        "review,rating,date,product,language\n"
        '"The support was helpful and quick.",5,2026-01-01,A,en\n'
        '"Delivery was late and product damaged.",2,2026-01-02,B,en\n'
        '"The app is easy to use.",4,2026-01-08,A,en\n'
        '"Neutral wording here.",3,2026-02-03,C,en\n'
    ).encode()
    upload = await client.post(
        f"/api/v1/workspaces/{workspace_id}/datasets",
        headers=headers,
        files={"file": ("analytics.csv", csv_data, "text/csv")},
    )
    assert upload.status_code == 201, upload.text
    dataset_id = upload.json()["dataset"]["id"]
    imported = await client.post(
        f"/api/v1/datasets/{dataset_id}/import",
        headers=headers,
        json={
            "review_text": "review", "rating": "rating", "review_date": "date",
            "product_identifier": "product", "language": "language",
        },
    )
    assert imported.status_code == 200, imported.text
    analyzed = await client.post(
        f"/api/v1/datasets/{dataset_id}/analysis", headers=headers
    )
    assert analyzed.status_code == 200, analyzed.text
    return token, workspace_id, dataset_id


def test_analytics_overview_aspects_trends_and_review_filters(client) -> None:
    async def flow() -> None:
        token, workspace_id, dataset_id = await _prepare_analyzed_workspace(client)
        headers = {"Authorization": f"Bearer {token}"}

        overview = await client.get(
            f"/api/v1/workspaces/{workspace_id}/analytics/overview", headers=headers
        )
        assert overview.status_code == 200
        summary = overview.json()
        assert summary["dataset_count"] == 1
        assert summary["total_reviews"] == summary["analyzed_reviews"] == 4
        assert summary["unanalyzed_reviews"] == 0
        assert summary["average_rating"] == 3.5
        assert {item["sentiment"]: item["count"] for item in summary["sentiments"]} == {
            "positive": 2, "negative": 1, "neutral": 1, "unknown": 0,
        }

        dataset_overview = await client.get(
            f"/api/v1/workspaces/{workspace_id}/analytics/overview?dataset_id={dataset_id}",
            headers=headers,
        )
        assert dataset_overview.json()["dataset_id"] == dataset_id

        aspects = await client.get(
            f"/api/v1/workspaces/{workspace_id}/analytics/aspects", headers=headers
        )
        assert {row["aspect_name"] for row in aspects.json()} >= {
            "service", "delivery", "quality", "usability",
        }

        trends = await client.get(
            f"/api/v1/workspaces/{workspace_id}/analytics/trends?granularity=month",
            headers=headers,
        )
        assert [(row["bucket_start"], row["total_reviews"]) for row in trends.json()] == [
            ("2026-01-01", 3), ("2026-02-01", 1),
        ]
        invalid_range = await client.get(
            f"/api/v1/workspaces/{workspace_id}/analytics/trends?date_from=2026-02-01&date_to=2026-01-01",
            headers=headers,
        )
        assert invalid_range.status_code == 422

        page = await client.get(
            f"/api/v1/workspaces/{workspace_id}/reviews?page=1&page_size=2&sort_by=rating_high",
            headers=headers,
        )
        assert page.status_code == 200
        assert page.json()["total"] == 4
        assert page.json()["pages"] == 2
        assert page.json()["items"][0]["rating"] == 5

        filtered = await client.get(
            f"/api/v1/workspaces/{workspace_id}/reviews?sentiment=negative&aspect=quality&rating_max=3&q=damaged",
            headers=headers,
        )
        assert filtered.status_code == 200
        assert filtered.json()["total"] == 1
        assert filtered.json()["items"][0]["text"] == "Delivery was late and product damaged."

    asyncio.run(flow())


def test_eda_and_churn_analytics(client) -> None:
    async def flow() -> None:
        token, workspace_id, dataset_id = await _prepare_analyzed_workspace(client)
        headers = {"Authorization": f"Bearer {token}"}

        eda = await client.get(
            f"/api/v1/workspaces/{workspace_id}/analytics/eda?dataset_id={dataset_id}",
            headers=headers,
        )
        assert eda.status_code == 200
        assert eda.json()["total_reviews"] == 4
        assert eda.json()["analyzed_reviews"] == 4
        assert eda.json()["rating_distribution"]
        assert eda.json()["text_length_buckets"]

        churn = await client.get(
            f"/api/v1/workspaces/{workspace_id}/analytics/churn?dataset_id={dataset_id}",
            headers=headers,
        )
        assert churn.status_code == 200
        summary = churn.json()
        assert summary["total_scored"] == 4
        assert summary["high_risk"] + summary["medium_risk"] + summary["low_risk"] == 4
        assert summary["predictions"]
        assert all(prediction["reasons"] for prediction in summary["predictions"])

    asyncio.run(flow())


def test_analytics_and_reviews_do_not_cross_workspace_ownership(client) -> None:
    async def flow() -> None:
        _, workspace_id, dataset_id = await _prepare_analyzed_workspace(client)
        other_token, other_workspace_id = await _account_workspace(client, "analytics-other")
        headers = {"Authorization": f"Bearer {other_token}"}
        overview = await client.get(
            f"/api/v1/workspaces/{workspace_id}/analytics/overview", headers=headers
        )
        reviews = await client.get(
            f"/api/v1/workspaces/{workspace_id}/reviews", headers=headers
        )
        wrong_dataset = await client.get(
            f"/api/v1/workspaces/{other_workspace_id}/analytics/overview?dataset_id={dataset_id}",
            headers=headers,
        )
        assert overview.status_code == reviews.status_code == wrong_dataset.status_code == 404

    asyncio.run(flow())
