"""Tests for baseline review analysis and isolated evaluation."""

import asyncio
from collections.abc import Generator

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
from app.ml.baseline import analyze_review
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

    test_settings = Settings(jwt_secret_key=TEST_SECRET)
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


async def _new_client(transport: httpx.ASGITransport) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def _create_account_workspace(client: httpx.AsyncClient, name: str) -> tuple[str, str]:
    email = f"{name}@example.com"
    password = "secure password 123"
    await client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    response = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    token = response.json()["access_token"]
    workspace = await client.post(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Analysis workspace"},
    )
    return token, workspace.json()["id"]


def test_model_handles_english_spanish_hinglish_and_unknown_language() -> None:
    english = analyze_review("The support was helpful and quick.", "en")
    spanish = analyze_review("El servicio fue muy bueno y amable.", "es")
    hinglish = analyze_review("Product bahut achha hai", "hinglish")
    unsupported = analyze_review("Le service est excellent.", "fr")

    assert english.sentiment == "positive"
    assert english.aspects[0].aspect_name == "service"
    assert spanish.sentiment == "positive"
    assert spanish.language == "es"
    assert hinglish.sentiment == "positive"
    assert hinglish.language == "hinglish"
    assert unsupported.sentiment == "unknown"
    assert unsupported.confidence is None


def test_analysis_job_persists_results_and_enforces_owner_scope(client) -> None:
    async def flow() -> None:
        owner_token, workspace_id = await _create_account_workspace(client, "analysis-owner")
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        upload = await client.post(
            f"/api/v1/workspaces/{workspace_id}/datasets",
            headers=owner_headers,
            files={
                "file": (
                    "reviews.csv",
                    "review,language\nThe support was helpful and quick.,en\nEl servicio fue muy bueno y amable.,es\nLe service est excellent.,fr\n".encode(),
                    "text/csv",
                )
            },
        )
        assert upload.status_code == 201, upload.text
        dataset_id = upload.json()["dataset"]["id"]
        imported = await client.post(
            f"/api/v1/datasets/{dataset_id}/import",
            headers=owner_headers,
            json={"review_text": "review", "language": "language"},
        )
        assert imported.status_code == 200

        started = await client.post(
            f"/api/v1/datasets/{dataset_id}/analysis", headers=owner_headers
        )
        assert started.status_code == 200, started.text
        job = started.json()
        assert job["status"] == "completed"
        assert job["progress"] == 100
        assert job["processed_reviews"] == job["total_reviews"] == 3

        status_response = await client.get(
            f"/api/v1/analysis/jobs/{job['id']}", headers=owner_headers
        )
        assert status_response.status_code == 200
        results = await client.get(
            f"/api/v1/datasets/{dataset_id}/analysis-results?limit=2&offset=0",
            headers=owner_headers,
        )
        assert len(results.json()) == 2
        remaining = await client.get(
            f"/api/v1/datasets/{dataset_id}/analysis-results?limit=2&offset=2",
            headers=owner_headers,
        )
        assert len(remaining.json()) == 1
        all_results = results.json() + remaining.json()
        assert any(result["sentiment"] == "unknown" for result in all_results)
        assert any(result["sentiment"] == "positive" for result in all_results)
        assert any(
            aspect["aspect_name"] == "service"
            for result in all_results
            for aspect in result["aspects"]
        )
        assert {result["model_name"] for result in all_results} <= {
            "airzipm/sentiment-analysis-muril-v2", "insightpulse-spanish-lexicon",
            "unsupported-language", "insightpulse-en-lexicon",
        }

        other_token, _ = await _create_account_workspace(client, "analysis-other")
        other_headers = {"Authorization": f"Bearer {other_token}"}
        hidden_job = await client.get(
            f"/api/v1/analysis/jobs/{job['id']}", headers=other_headers
        )
        hidden_results = await client.get(
            f"/api/v1/datasets/{dataset_id}/analysis-results", headers=other_headers
        )
        assert hidden_job.status_code == hidden_results.status_code == 404

    asyncio.run(flow())


def test_evaluation_is_explicitly_separate_and_never_imports_examples(client) -> None:
    async def flow() -> None:
        token, workspace_id = await _create_account_workspace(client, "evaluation-user")
        headers = {"Authorization": f"Bearer {token}"}
        response = await client.get("/api/v1/analysis/evaluation", headers=headers)
        assert response.status_code == 200
        report = response.json()
        assert report["evaluation_only"] is True
        assert report["overall"]["total"] == 15
        assert set(report["by_language"]) == {"en", "es", "hinglish"}
        assert "not representative" in report["notice"]

        datasets = await client.get(
            f"/api/v1/workspaces/{workspace_id}/datasets", headers=headers
        )
        assert datasets.json() == []

    asyncio.run(flow())


def test_english_article_and_offline_prediction(monkeypatch):
    from app.ml import baseline

    monkeypatch.setattr(baseline, "_sentiment_pipeline", lambda: None)
    prediction = analyze_review("The delivery was late.")
    assert prediction.language == "en"
    assert prediction.sentiment == "negative"
    assert prediction.model_name == "insightpulse-en-lexicon"
    assert analyze_review("Product bahut achha hai").language == "hinglish"
