"""Deterministic analytics and review-exploration responses."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class SentimentCount(BaseModel):
    sentiment: Literal["positive", "negative", "neutral", "unknown"]
    count: int
    percentage: float


class OverviewRead(BaseModel):
    workspace_id: UUID
    dataset_id: UUID | None
    dataset_count: int
    total_reviews: int
    analyzed_reviews: int
    unanalyzed_reviews: int
    average_rating: float | None
    sentiments: list[SentimentCount]


class AspectSentimentCount(BaseModel):
    sentiment: Literal["positive", "negative", "neutral", "unknown"]
    count: int


class AspectSummary(BaseModel):
    aspect_name: str
    mention_count: int
    sentiments: list[AspectSentimentCount]


class TrendPoint(BaseModel):
    bucket_start: date
    total_reviews: int
    analyzed_reviews: int
    unanalyzed_reviews: int
    positive: int
    negative: int
    neutral: int
    unknown: int


class ReviewExploreRead(BaseModel):
    id: UUID
    dataset_id: UUID
    dataset_name: str
    text: str
    rating: float | None
    review_date: date | None
    product_identifier: str | None
    language: str | None
    sentiment: str | None
    confidence: float | None


class ReviewPage(BaseModel):
    items: list[ReviewExploreRead]
    total: int
    page: int
    page_size: int
    pages: int
