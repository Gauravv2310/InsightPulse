"""Analysis job, result, and evaluation response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AnalysisJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dataset_id: UUID
    status: str
    progress: int
    total_reviews: int
    processed_reviews: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None


class AspectRead(BaseModel):
    aspect_name: str
    sentiment: str
    confidence: float | None
    evidence_text: str | None


class ReviewAnalysisRead(BaseModel):
    model_name: str
    model_version: str | None
    review_id: UUID
    text: str
    language: str
    sentiment: str
    confidence: float | None
    aspects: list[AspectRead]


class EvaluationRead(BaseModel):
    model_name: str
    model_version: str
    evaluation_only: bool
    notice: str
    overall: dict[str, int | float]
    by_language: dict[str, dict[str, int | float]]
