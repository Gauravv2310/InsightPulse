"""Deterministic workspace aggregates over imported reviews and predictions."""

from collections import defaultdict
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.services.themes import Evidence, discover
from app.models.analysis import AspectResult, SentimentResult
from app.models.dataset import Dataset, Review
from app.schemas.analytics import (
    AspectSentimentCount,
    AspectSummary,
    OverviewRead,
    SentimentCount,
    TrendPoint,
)

SENTIMENT_LABELS = ("positive", "negative", "neutral", "unknown")


def _dataset_scope(db: Session, workspace_id: UUID, dataset_id: UUID | None) -> None:
    if dataset_id is not None and db.scalar(
        select(Dataset.id).where(
            Dataset.id == dataset_id, Dataset.workspace_id == workspace_id
        )
    ) is None:
        raise ValueError("Dataset not found in this workspace")


def _review_filters(workspace_id: UUID, dataset_id: UUID | None):
    conditions = [Dataset.workspace_id == workspace_id]
    if dataset_id is not None:
        conditions.append(Review.dataset_id == dataset_id)
    return conditions


def get_overview(
    db: Session, workspace_id: UUID, dataset_id: UUID | None = None,
    *, evidence: Evidence | None = None,
) -> OverviewRead:
    _dataset_scope(db, workspace_id, dataset_id)
    conditions = _review_filters(workspace_id, dataset_id)
    dataset_count_stmt = select(func.count(Dataset.id)).where(Dataset.workspace_id == workspace_id)
    if dataset_id is not None:
        dataset_count_stmt = dataset_count_stmt.where(Dataset.id == dataset_id)
    dataset_count = db.scalar(dataset_count_stmt) or 0
    total_reviews = db.scalar(
        select(func.count(Review.id)).join(Dataset).where(*conditions)
    ) or 0
    analyzed = dict(
        db.execute(
            select(SentimentResult.overall_sentiment, func.count(SentimentResult.id))
            .join(Review, SentimentResult.review_id == Review.id)
            .join(Dataset, Review.dataset_id == Dataset.id)
            .where(*conditions)
            .group_by(SentimentResult.overall_sentiment)
        ).all()
    )
    analyzed_total = sum(analyzed.values())
    sentiments = [
        SentimentCount(
            sentiment=label,
            count=analyzed.get(label, 0),
            percentage=round(100 * analyzed.get(label, 0) / analyzed_total, 2)
            if analyzed_total
            else 0.0,
        )
        for label in SENTIMENT_LABELS
    ]
    average_rating = db.scalar(
        select(func.avg(Review.rating)).join(Dataset).where(*conditions)
    )
    return OverviewRead(
        workspace_id=workspace_id,
        dataset_id=dataset_id,
        dataset_count=int(dataset_count),
        total_reviews=int(total_reviews),
        analyzed_reviews=int(analyzed_total),
        unanalyzed_reviews=int(total_reviews - analyzed_total),
        average_rating=round(float(average_rating), 2) if average_rating is not None else None,
        sentiments=sentiments,
        themes=(evidence or discover(db, workspace_id, dataset_id)).themes,
    )


def get_aspect_summary(
    db: Session, workspace_id: UUID, dataset_id: UUID | None = None
) -> list[AspectSummary]:
    _dataset_scope(db, workspace_id, dataset_id)
    conditions = _review_filters(workspace_id, dataset_id)
    rows = db.execute(
        select(AspectResult.aspect_name, AspectResult.sentiment, func.count(AspectResult.id))
        .join(Review, AspectResult.review_id == Review.id)
        .join(Dataset, Review.dataset_id == Dataset.id)
        .where(*conditions)
        .group_by(AspectResult.aspect_name, AspectResult.sentiment)
        .order_by(AspectResult.aspect_name, AspectResult.sentiment)
    ).all()
    grouped: dict[str, dict[str, int]] = defaultdict(dict)
    for aspect, sentiment, count in rows:
        grouped[aspect][sentiment] = int(count)
    return [
        AspectSummary(
            aspect_name=aspect,
            mention_count=sum(counts.values()),
            sentiments=[
                AspectSentimentCount(sentiment=label, count=counts.get(label, 0))
                for label in SENTIMENT_LABELS
            ],
        )
        for aspect, counts in sorted(grouped.items())
    ]


def get_review_trends(
    db: Session,
    workspace_id: UUID,
    granularity: Literal["day", "week", "month"],
    dataset_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[TrendPoint]:
    _dataset_scope(db, workspace_id, dataset_id)
    if date_from and date_to and date_from > date_to:
        raise ValueError("date_from must be on or before date_to")
    conditions = _review_filters(workspace_id, dataset_id)
    conditions.append(Review.review_date.is_not(None))
    if date_from:
        conditions.append(Review.review_date >= date_from)
    if date_to:
        conditions.append(Review.review_date <= date_to)
    rows = db.execute(
        select(Review.review_date, SentimentResult.overall_sentiment)
        .join(Dataset, Review.dataset_id == Dataset.id)
        .outerjoin(SentimentResult, SentimentResult.review_id == Review.id)
        .where(*conditions)
        .order_by(Review.review_date)
    ).all()
    counts: dict[date, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for review_date, sentiment in rows:
        if granularity == "week":
            bucket = review_date - timedelta(days=review_date.weekday())
        elif granularity == "month":
            bucket = review_date.replace(day=1)
        else:
            bucket = review_date
        if sentiment is None:
            counts[bucket]["unanalyzed"] += 1
        else:
            counts[bucket][sentiment] += 1
    return [
        TrendPoint(
            bucket_start=bucket,
            total_reviews=sum(values.values()),
            analyzed_reviews=sum(values.get(label, 0) for label in SENTIMENT_LABELS),
            unanalyzed_reviews=values.get("unanalyzed", 0),
            positive=values.get("positive", 0),
            negative=values.get("negative", 0),
            neutral=values.get("neutral", 0),
            unknown=values.get("unknown", 0),
        )
        for bucket, values in sorted(counts.items())
    ]


def get_eda_summary(
    db: Session, workspace_id: UUID, dataset_id: UUID | None = None
):
    from app.schemas.analytics import DistributionItem, EDASummary

    _dataset_scope(db, workspace_id, dataset_id)
    conditions = _review_filters(workspace_id, dataset_id)
    reviews = list(db.scalars(
        select(Review)
        .join(Dataset, Review.dataset_id == Dataset.id)
        .where(*conditions)
        .order_by(Review.id)
    ))

    def distribution(values: list[str | None], limit: int | None = None) -> list[DistributionItem]:
        counts: dict[str, int] = defaultdict(int)
        for value in values:
            label = (value or "Missing").strip() or "Missing"
            counts[label] += 1
        rows = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        if limit is not None:
            rows = rows[:limit]
        total = sum(counts.values()) or 1
        return [DistributionItem(label=label, count=count, percentage=round(count * 100 / total, 2)) for label, count in rows]

    analyzed = db.scalar(
        select(func.count(SentimentResult.id))
        .join(Review, SentimentResult.review_id == Review.id)
        .join(Dataset, Review.dataset_id == Dataset.id)
        .where(*conditions)
    ) or 0
    ratings = [str(int(review.rating)) if review.rating is not None and review.rating.is_integer() else str(review.rating) for review in reviews if review.rating is not None]
    text_lengths = [len(review.original_text) for review in reviews]
    buckets = {"0–50 chars": 0, "51–150 chars": 0, "151–300 chars": 0, "301+ chars": 0}
    for length in text_lengths:
        if length <= 50:
            buckets["0–50 chars"] += 1
        elif length <= 150:
            buckets["51–150 chars"] += 1
        elif length <= 300:
            buckets["151–300 chars"] += 1
        else:
            buckets["301+ chars"] += 1
    total = len(reviews) or 1

    return EDASummary(
        workspace_id=workspace_id,
        dataset_id=dataset_id,
        total_reviews=len(reviews),
        analyzed_reviews=int(analyzed),
        missing_ratings=sum(review.rating is None for review in reviews),
        missing_dates=sum(review.review_date is None for review in reviews),
        missing_products=sum(not review.product_identifier for review in reviews),
        average_text_length=round(sum(text_lengths) / total, 2),
        rating_distribution=distribution(ratings),
        language_distribution=distribution([review.language for review in reviews], limit=10),
        product_distribution=distribution([review.product_identifier for review in reviews], limit=10),
        text_length_buckets=[DistributionItem(label=label, count=count, percentage=round(count * 100 / total, 2)) for label, count in buckets.items()],
    )


def get_churn_predictions(db: Session, workspace_id: UUID, dataset_id: UUID | None = None, limit: int = 100):
    from app.schemas.analytics import ChurnPrediction, ChurnPredictionSummary

    _dataset_scope(db, workspace_id, dataset_id)
    conditions = _review_filters(workspace_id, dataset_id)
    records = db.execute(
        select(Review, SentimentResult)
        .join(Dataset, Review.dataset_id == Dataset.id)
        .outerjoin(SentimentResult, SentimentResult.review_id == Review.id)
        .where(*conditions)
        .order_by(Review.id)
        .limit(limit)
    ).all()

    predictions: list[ChurnPrediction] = []
    for review, sentiment in records:
        score = 0.08
        reasons: list[str] = []
        if review.rating is not None:
            if review.rating <= 2:
                score += 0.55
                reasons.append("Low customer rating")
            elif review.rating <= 3:
                score += 0.28
                reasons.append("Below-average customer rating")
        if sentiment:
            if sentiment.overall_sentiment == "negative":
                score += 0.30
                reasons.append("Negative sentiment")
            elif sentiment.overall_sentiment == "neutral":
                score += 0.10
                reasons.append("Neutral sentiment")
        negative_aspects = db.scalars(
            select(AspectResult.aspect_name)
            .where(AspectResult.review_id == review.id, AspectResult.sentiment == "negative")
        ).all()
        if negative_aspects:
            score += min(0.18, 0.06 * len(negative_aspects))
            reasons.append("Negative aspects: " + ", ".join(sorted(set(negative_aspects))))
        probability = round(min(score, 0.99), 3)
        level = "high" if probability >= 0.70 else "medium" if probability >= 0.40 else "low"
        if not reasons:
            reasons.append("No strong churn-risk signals in the available fields")
        predictions.append(ChurnPrediction(
            review_id=review.id,
            text=review.original_text,
            rating=review.rating,
            sentiment=sentiment.overall_sentiment if sentiment else None,
            risk_probability=probability,
            risk_level=level,
            reasons=reasons,
        ))

    predictions.sort(key=lambda item: (-item.risk_probability, str(item.review_id)))
    return ChurnPredictionSummary(
        workspace_id=workspace_id,
        dataset_id=dataset_id,
        model_name="InsightPulse explainable churn-risk baseline",
        method="Deterministic rule-based risk score from rating, sentiment, and negative aspects",
        total_scored=len(predictions),
        high_risk=sum(item.risk_level == "high" for item in predictions),
        medium_risk=sum(item.risk_level == "medium" for item in predictions),
        low_risk=sum(item.risk_level == "low" for item in predictions),
        predictions=predictions,
    )
