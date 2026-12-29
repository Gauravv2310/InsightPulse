"""Deterministic analytics and review-exploration responses."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class SentimentCount(BaseModel):
    sentiment: Literal["positive", "negative", "neutral", "unknown"]
    count: int
    percentage: float


class ReviewPhrase(BaseModel):
    phrase: str
    count: int


class OverviewRead(BaseModel):
    workspace_id: UUID
    dataset_id: UUID | None
    dataset_count: int
    total_reviews: int
    analyzed_reviews: int
    unanalyzed_reviews: int
    average_rating: float | None
    sentiments: list[SentimentCount]
    themes: dict[str, list[ReviewPhrase]]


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


class DistributionItem(BaseModel):
    label: str
    count: int
    percentage: float


class EDASummary(BaseModel):
    workspace_id: UUID
    dataset_id: UUID | None
    total_reviews: int
    analyzed_reviews: int
    missing_ratings: int
    missing_dates: int
    missing_products: int
    average_text_length: float
    rating_distribution: list[DistributionItem]
    language_distribution: list[DistributionItem]
    product_distribution: list[DistributionItem]
    text_length_buckets: list[DistributionItem]


class ChurnPrediction(BaseModel):
    review_id: UUID
    text: str
    rating: float | None
    sentiment: str | None
    risk_probability: float
    risk_level: Literal["low", "medium", "high"]
    reasons: list[str]


class ChurnPredictionSummary(BaseModel):
    workspace_id: UUID
    dataset_id: UUID | None
    model_name: str
    method: str
    total_scored: int
    high_risk: int
    medium_risk: int
    low_risk: int
    predictions: list[ChurnPrediction]
