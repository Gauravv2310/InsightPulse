"""Tests for cited assistant answers and report downloads."""

import asyncio
import csv
import io
from collections.abc import Generator
from pathlib import Path
import shutil
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from pypdf import PdfReader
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
    test_settings = Settings(jwt_secret_key=TEST_SECRET, upload_dir=upload_dir, assistant_provider="extractive")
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


async def _make_data(client: httpx.AsyncClient, username: str) -> tuple[str, str, str]:
    email, password = f"{username}@example.com", "secure password 123"
    registered = await client.post(
        "/api/v1/auth/register",
        json={"name": username, "email": email, "password": password},
    )
    assert registered.status_code == 201
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    workspace = await client.post("/api/v1/workspaces", headers=headers, json={"name": "Support feedback"})
    workspace_id = workspace.json()["id"]
    csv_file = io.StringIO(newline="")
    writer = csv.writer(csv_file)
    writer.writerows([
        ["review", "rating", "date", "language"],
        ["The support team was helpful and quick.", "5", "2026-10-01", "en"],
        ["Delivery was late and product damaged.", "2", "2026-10-02", "en"],
        ["The app is easy to use.", "4", "2026-10-03", "en"],
        ['=HYPERLINK("http://example.test","click")', "3", "2026-10-04", "en"],
    ])
    uploaded = await client.post(
        f"/api/v1/workspaces/{workspace_id}/datasets",
        headers=headers,
        files={"file": ("reviews.csv", csv_file.getvalue().encode(), "text/csv")},
    )
    assert uploaded.status_code == 201, uploaded.text
    dataset_id = uploaded.json()["dataset"]["id"]
    imported = await client.post(
        f"/api/v1/datasets/{dataset_id}/import", headers=headers,
        json={"review_text": "review", "rating": "rating", "review_date": "date", "language": "language"},
    )
    assert imported.status_code == 200, imported.text
    analyzed = await client.post(f"/api/v1/datasets/{dataset_id}/analysis", headers=headers)
    assert analyzed.status_code == 200, analyzed.text
    return token, workspace_id, dataset_id


def test_assistant_stores_review_citations_and_recommendation_provenance(client) -> None:
    async def flow() -> None:
        token, workspace_id, dataset_id = await _make_data(client, "assistant-user")
        headers = {"Authorization": f"Bearer {token}"}
        created = await client.post(
            f"/api/v1/workspaces/{workspace_id}/assistant/conversations",
            headers=headers, json={"dataset_id": dataset_id},
        )
        assert created.status_code == 201, created.text
        conversation_id = created.json()["id"]
        turn = await client.post(
            f"/api/v1/assistant/conversations/{conversation_id}/messages",
            headers=headers,
            json={"question": "What are customers saying about delivery?"},
        )
        assert turn.status_code == 200, turn.text
        response = turn.json()
        assert response["provider"] == "extractive"
        assert response["citations"]
        assert any("Delivery was late" in item["quote"] for item in response["citations"])
        assert "database" in response["provenance"]
        assert response["assistant_message"]["metadata_json"]["citations"]

        history = await client.get(f"/api/v1/assistant/conversations/{conversation_id}", headers=headers)
        assert history.status_code == 200
        assert [message["role"] for message in history.json()["messages"]] == ["user", "assistant"]

        totals = await client.post(
            f"/api/v1/assistant/conversations/{conversation_id}/messages",
            headers=headers, json={"question": "How many reviews are in this dataset?"},
        )
        assert totals.status_code == 200
        assert "4 imported reviews" in totals.json()["answer"]

        improvement = await client.post(
            f"/api/v1/assistant/conversations/{conversation_id}/messages",
            headers=headers,
            json={"question": "How can we improve the customer experience?"},
        )
        assert improvement.status_code == 200
        assert improvement.json()["recommendations"] == []
        assert "Delivery was late" in improvement.json()["answer"]
        assert "Evidence only" in improvement.json()["provenance"]

        problem = await client.post(
            f"/api/v1/assistant/conversations/{conversation_id}/messages",
            headers=headers,
            json={"question": "What problem do customers mention most?"},
        )
        assert problem.status_code == 200
        assert "negative" in problem.json()["answer"]
        assert problem.json()["citations"]

    asyncio.run(flow())


def test_csv_and_pdf_exports_include_provenance_and_are_owner_scoped(client) -> None:
    async def flow() -> None:
        token, workspace_id, dataset_id = await _make_data(client, "export-user")
        headers = {"Authorization": f"Bearer {token}"}
        csv_response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/exports/reviews.csv?dataset_id={dataset_id}",
            headers=headers,
        )
        assert csv_response.status_code == 200
        assert "model_name" in csv_response.text
        csv_rows = list(csv.reader(io.StringIO(csv_response.content.decode("utf-8-sig"))))
        review_text_index = csv_rows[0].index("review_text")
        assert any(row[review_text_index].startswith("'=HYPERLINK") for row in csv_rows[1:])

        pdf_response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/exports/report.pdf?dataset_id={dataset_id}",
            headers=headers,
        )
        assert pdf_response.status_code == 200
        assert pdf_response.content.startswith(b"%PDF-")
        pdf = PdfReader(io.BytesIO(pdf_response.content))
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        assert "Customer feedback report" in text
        assert "Method and provenance" in text
        assert "Review evidence" in text

        stranger_email, stranger_password = "export-stranger@example.com", "secure password 123"
        await client.post("/api/v1/auth/register", json={"name": "Stranger", "email": stranger_email, "password": stranger_password})
        stranger = await client.post("/api/v1/auth/login", json={"email": stranger_email, "password": stranger_password})
        stranger_headers = {"Authorization": f"Bearer {stranger.json()['access_token']}"}
        hidden_csv = await client.get(f"/api/v1/workspaces/{workspace_id}/exports/reviews.csv", headers=stranger_headers)
        hidden_pdf = await client.get(f"/api/v1/workspaces/{workspace_id}/exports/report.pdf", headers=stranger_headers)
        assert hidden_csv.status_code == hidden_pdf.status_code == 404

    asyncio.run(flow())


def test_phase8_integrated_customer_feedback_flow(client) -> None:
    """Exercise the main API journey with one isolated SQLite-backed account."""
    async def flow() -> None:
        token, workspace_id, dataset_id = await _make_data(client, "phase8-integration")
        headers = {"Authorization": f"Bearer {token}"}

        overview = await client.get(
            f"/api/v1/workspaces/{workspace_id}/analytics/overview", headers=headers
        )
        assert overview.status_code == 200, overview.text
        assert overview.json()["total_reviews"] == overview.json()["analyzed_reviews"] == 4

        reviews = await client.get(
            f"/api/v1/workspaces/{workspace_id}/reviews", headers=headers
        )
        assert reviews.status_code == 200, reviews.text
        assert reviews.json()["total"] == 4

        conversation = await client.post(
            f"/api/v1/workspaces/{workspace_id}/assistant/conversations",
            headers=headers,
            json={"dataset_id": dataset_id},
        )
        assert conversation.status_code == 201, conversation.text
        answer = await client.post(
            f"/api/v1/assistant/conversations/{conversation.json()['id']}/messages",
            headers=headers,
            json={"question": "What are customers saying about delivery?"},
        )
        assert answer.status_code == 200, answer.text
        assert answer.json()["citations"]

        csv_export = await client.get(
            f"/api/v1/workspaces/{workspace_id}/exports/reviews.csv?dataset_id={dataset_id}",
            headers=headers,
        )
        pdf_export = await client.get(
            f"/api/v1/workspaces/{workspace_id}/exports/report.pdf?dataset_id={dataset_id}",
            headers=headers,
        )
        assert csv_export.status_code == 200
        assert "review_text" in csv_export.text
        assert pdf_export.status_code == 200
        assert pdf_export.content.startswith(b"%PDF-")

    asyncio.run(flow())


def test_local_action_plan_and_fallback(client, monkeypatch):
    import json
    from app.ml import baseline

    monkeypatch.setattr(baseline, "_sentiment_pipeline", lambda: None)
    settings = client._transport.app.dependency_overrides[get_settings]()
    settings.assistant_provider = "ollama"
    settings.ollama_model = "mistral"
    requests = []

    def generate(url, **kwargs):
        if url.endswith("/api/show"):
            assert kwargs["json"] == {"model": "mistral"}
            return httpx.Response(200, request=httpx.Request("POST", url), json={"details": {}})
        assert url == f"http://127.0.0.1:{settings.ollama_port}/api/chat"
        assert kwargs["trust_env"] is False
        body = kwargs["json"]
        assert not body["stream"] and body["model"] == "mistral"
        data = json.loads(body["messages"][-1]["content"])
        requests.append(data)
        if len(requests) == 3:
            raise httpx.ReadTimeout("timeout")
        output = {
            "answer": "Customers describe late deliveries and helpful support.",
            "recommendations": [{
                "source": 1, "change": "Send delivery alerts when a shipment runs late.",
                "metric": "Late orders per week",
            }] if len(requests) == 1 else [],
        }
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"done": True, "message": {"content": json.dumps(output)}})

    monkeypatch.setattr(httpx, "post", generate)

    async def flow():
        token, workspace_id, dataset_id = await _make_data(client, "ollama-test")
        headers = {"Authorization": f"Bearer {token}"}
        thread = await client.post(f"/api/v1/workspaces/{workspace_id}/assistant/conversations",
                                   headers=headers, json={"dataset_id": dataset_id})
        url = f"/api/v1/assistant/conversations/{thread.json()['id']}/messages"

        async def ask(question):
            response = await client.post(url, headers=headers, json={"question": question})
            assert response.status_code == 200, response.text
            return response.json()

        plan = await ask("Why are reviews negative or positive? Give solutions.")
        assert {c["sentiment"] for c in plan["citations"]} == {"negative", "positive"}
        assert all(c["dataset_id"] == dataset_id for c in plan["citations"])
        assert plan["provider"] == "ollama"
        assert plan["assistant_message"]["metadata_json"]["recommendations"] == plan["recommendations"]
        assert plan["recommendations"] == ["[1] Send delivery alerts when a shipment runs late.  •  Track: Late orders per week"]
        for warning in ("invalid plan", "timed out"):
            fallback = await ask("Suggest solutions for negative delivery reviews")
            assert fallback["provider"] == "extractive"
            assert warning in fallback["provenance"]
            assert not fallback["recommendations"]
            assert "Delivery was late" in fallback["answer"]
            assert {row["sentiment"] for row in requests[-1]["sample"]} == {"negative"}
        assert not (await ask("Why is packaging negative?"))["citations"]
        assert "4 imported reviews" in (await ask("How many reviews?"))["answer"]
        assert len(requests) == 3

    asyncio.run(flow())


def test_remote_alias_is_rejected_before_sending_reviews(monkeypatch):
    from app.services.assistant import AssistantProviderError, EvidenceContext, ollama_answer

    def remote(url, **kwargs):
        assert url.endswith("/api/show")
        assert kwargs["json"] == {"model": "local-alias"}
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"remote_host": "https://example.invalid"})

    monkeypatch.setattr(httpx, "post", remote)
    with pytest.raises(AssistantProviderError, match="locally installed"):
        ollama_answer(Settings(ollama_model="local-alias"), EvidenceContext("private", {}, [], []))


def test_same_question_uses_only_selected_business_and_all_rows(client, monkeypatch):
    import json
    from app.ml import baseline

    monkeypatch.setattr(baseline, "_sentiment_pipeline", lambda: None)
    settings = client._transport.app.dependency_overrides[get_settings]()
    settings.assistant_provider = "ollama"
    prompts = []

    def model(url, **kwargs):
        request = httpx.Request("POST", url)
        if url.endswith("/show"):
            return httpx.Response(200, request=request, json={"details": {}})
        data = json.loads(kwargs["json"]["messages"][-1]["content"])
        prompts.append(data)
        phrase = data["facts"]["themes"]["negative"][0]["phrase"]
        output = {
            "answer": "Evidence mentions " + phrase,
            "recommendations": [
                {"source": 1, "change": f"Measure {phrase} before each shift.", "metric": "minutes"},
                {"source": 8, "change": "Fabricate a missing source.", "metric": "minutes"},
                {"source": 1, "change": "Offer unrelated shipping discounts.", "metric": "orders"},
            ],
        }
        return httpx.Response(200, request=request, json={"done": True, "message": {"content": json.dumps(output)}})

    monkeypatch.setattr(httpx, "post", model)

    async def flow():
        token, wid, _ = await _make_data(client, "business-owner")
        headers = {"Authorization": f"Bearer {token}"}
        question = "Which part of my business should I improve?"
        for subject in ("table service", "spreadsheet export"):
            rows = [f"{subject} was slow on day {i}" for i in range(9)]
            rows += ["Excellent staff", "No comment", "The app was broken"]
            data = ("review\n" + "\n".join(rows)).encode()
            upload = await client.post(f"/api/v1/workspaces/{wid}/datasets", headers=headers,
                                       files={"file": (subject + ".csv", data, "text/csv")})
            did = upload.json()["dataset"]["id"]
            for path, payload in [("import", {"review_text": "review"}), ("analysis", {})]:
                response = await client.post(f"/api/v1/datasets/{did}/{path}", headers=headers, json=payload)
                assert response.status_code == 200
            stats = await client.get(f"/api/v1/workspaces/{wid}/analytics/overview?dataset_id={did}", headers=headers)
            assert stats.json()["themes"]["negative"][0] == {"phrase": subject, "count": 9}
            thread = await client.post(f"/api/v1/workspaces/{wid}/assistant/conversations",
                                       headers=headers, json={"dataset_id": did})
            url = f"/api/v1/assistant/conversations/{thread.json()['id']}/messages"
            turn = (await client.post(url, headers=headers, json={"question": question})).json()
            assert turn["provider"] == "ollama"
            assert len(turn["recommendations"]) == 1
            assert subject in turn["recommendations"][0]
            assert all(c["dataset_id"] == did for c in turn["citations"])
            assert subject in turn["citations"][0]["quote"]
            assert "9 reviews" in turn["answer"]
        assert len(prompts) == 2
        assert "spreadsheet" not in str(prompts[0])
        assert "table service" not in str(prompts[1])

    asyncio.run(flow())


def test_restaurant_question_and_absent_sentiment(client, monkeypatch):
    from app.ml import baseline
    monkeypatch.setattr(baseline, "_sentiment_pipeline", lambda: None)

    async def flow():
        token, wid, _ = await _make_data(client, "restaurant-owner")
        headers = {"Authorization": f"Bearer {token}"}
        data = b"review\nSlow table service at lunch\nSlow table service at dinner\nSlow table service in the restaurant\n"
        upload = await client.post(f"/api/v1/workspaces/{wid}/datasets", headers=headers,
                                   files={"file": ("reviews.csv", data, "text/csv")})
        did = upload.json()["dataset"]["id"]
        thread = await client.post(f"/api/v1/workspaces/{wid}/assistant/conversations",
                                   headers=headers, json={"dataset_id": did})
        url = f"/api/v1/assistant/conversations/{thread.json()['id']}/messages"

        async def ask(text):
            return (await client.post(url, headers=headers, json={"question": text})).json()

        question = "Which part of the restaurant do I have to improve?"
        assert not (await ask(question))["citations"]
        await client.post(f"/api/v1/datasets/{did}/import", headers=headers, json={"review_text": "review"})
        await client.post(f"/api/v1/datasets/{did}/analysis", headers=headers)
        result = await ask(question)
        assert "3 reviews" in result["answer"]
        assert len(result["citations"]) == 3
        absent = await ask("What are the positive reviews?")
        assert not absent["citations"] and not absent["recommendations"]

    asyncio.run(flow())
