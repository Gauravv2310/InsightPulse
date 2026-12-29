"""Owner-scoped dashboard aggregates and searchable review pages."""

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.analysis import AspectResult, SentimentResult
from app.models.dataset import Dataset, Review
from app.models.user import User, Workspace
from app.schemas.analytics import (
    AspectSummary,
    ChurnPredictionSummary,
    EDASummary,
    OverviewRead,
    ReviewExploreRead,
    ReviewPage,
    TrendPoint,
)
from app.services.analytics import (
    get_aspect_summary,
    get_churn_predictions,
    get_eda_summary,
    get_overview,
    get_review_trends,
)

router = APIRouter(tags=["analytics", "reviews"])


def _owned_workspace(db: Session, workspace_id: UUID, user: User) -> None:
    exists = db.scalar(
        select(Workspace.id).where(
            Workspace.id == workspace_id, Workspace.owner_id == user.id
        )
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Workspace not found")


def _check_dataset_scope(db: Session, workspace_id: UUID, dataset_id: UUID | None) -> None:
    if dataset_id is not None and db.scalar(
        select(Dataset.id).where(
            Dataset.id == dataset_id, Dataset.workspace_id == workspace_id
        )
    ) is None:
        raise HTTPException(status_code=404, detail="Dataset not found in this workspace")


@router.get("/workspaces/{workspace_id}/analytics/overview", response_model=OverviewRead)
def analytics_overview(
    workspace_id: UUID,
    dataset_id: UUID | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> OverviewRead:
    _owned_workspace(db, workspace_id, user)
    _check_dataset_scope(db, workspace_id, dataset_id)
    return get_overview(db, workspace_id, dataset_id)


@router.get("/workspaces/{workspace_id}/analytics/aspects", response_model=list[AspectSummary])
def analytics_aspects(
    workspace_id: UUID,
    dataset_id: UUID | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[AspectSummary]:
    _owned_workspace(db, workspace_id, user)
    _check_dataset_scope(db, workspace_id, dataset_id)
    return get_aspect_summary(db, workspace_id, dataset_id)


@router.get("/workspaces/{workspace_id}/analytics/trends", response_model=list[TrendPoint])
def analytics_trends(
    workspace_id: UUID,
    granularity: Literal["day", "week", "month"] = "day",
    dataset_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[TrendPoint]:
    _owned_workspace(db, workspace_id, user)
    _check_dataset_scope(db, workspace_id, dataset_id)
    try:
        return get_review_trends(
            db, workspace_id, granularity, dataset_id, date_from, date_to
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/workspaces/{workspace_id}/reviews", response_model=ReviewPage)
def explore_reviews(
    workspace_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    dataset_id: UUID | None = None,
    q: str | None = Query(default=None, min_length=1, max_length=200),
    sentiment: Literal["positive", "negative", "neutral", "unknown"] | None = None,
    aspect: str | None = Query(default=None, min_length=1, max_length=100),
    aspect_sentiment: Literal["positive", "negative", "neutral", "unknown"] | None = None,
    rating_min: float | None = Query(default=None, ge=0, le=5),
    rating_max: float | None = Query(default=None, ge=0, le=5),
    language: str | None = Query(default=None, min_length=2, max_length=16),
    date_from: date | None = None,
    date_to: date | None = None,
    sort_by: Literal["newest", "oldest", "rating_high", "rating_low"] = "newest",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ReviewPage:
    _owned_workspace(db, workspace_id, user)
    _check_dataset_scope(db, workspace_id, dataset_id)
    if rating_min is not None and rating_max is not None and rating_min > rating_max:
        raise HTTPException(status_code=422, detail="rating_min must be less than or equal to rating_max")
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from must be on or before date_to")

    filters = [Workspace.id == workspace_id]
    if dataset_id:
        filters.append(Review.dataset_id == dataset_id)
    if q:
        escaped_query = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        filters.append(Review.original_text.ilike(f"%{escaped_query}%", escape="\\"))
    if sentiment:
        filters.append(SentimentResult.overall_sentiment == sentiment)
    if aspect:
        aspect_exists = select(AspectResult.id).where(
            AspectResult.review_id == Review.id,
            func.lower(AspectResult.aspect_name) == aspect.casefold(),
        )
        if aspect_sentiment:
            aspect_exists = aspect_exists.where(AspectResult.sentiment == aspect_sentiment)
        filters.append(aspect_exists.exists())
    elif aspect_sentiment:
        raise HTTPException(status_code=422, detail="aspect_sentiment requires an aspect filter")
    if rating_min is not None:
        filters.append(Review.rating >= rating_min)
    if rating_max is not None:
        filters.append(Review.rating <= rating_max)
    if language:
        filters.append(func.lower(Review.language) == language.casefold())
    if date_from:
        filters.append(Review.review_date >= date_from)
    if date_to:
        filters.append(Review.review_date <= date_to)

    source = (
        select(Review, Dataset.name, SentimentResult)
        .join(Dataset, Review.dataset_id == Dataset.id)
        .join(Workspace, Dataset.workspace_id == Workspace.id)
        .outerjoin(SentimentResult, SentimentResult.review_id == Review.id)
        .where(*filters)
    )
    total = db.scalar(
        select(func.count(Review.id))
        .join(Dataset, Review.dataset_id == Dataset.id)
        .join(Workspace, Dataset.workspace_id == Workspace.id)
        .outerjoin(SentimentResult, SentimentResult.review_id == Review.id)
        .where(*filters)
    ) or 0
    if sort_by == "oldest":
        ordering = (Review.review_date.asc().nullslast(), Review.id.asc())
    elif sort_by == "rating_high":
        ordering = (Review.rating.desc().nullslast(), Review.id.asc())
    elif sort_by == "rating_low":
        ordering = (Review.rating.asc().nullslast(), Review.id.asc())
    else:
        ordering = (Review.review_date.desc().nullslast(), Review.id.asc())
    records = db.execute(
        source.order_by(*ordering).offset((page - 1) * page_size).limit(page_size)
    ).all()
    items = [
        ReviewExploreRead(
            id=review.id,
            dataset_id=review.dataset_id,
            dataset_name=dataset_name,
            text=review.original_text,
            rating=review.rating,
            review_date=review.review_date,
            product_identifier=review.product_identifier,
            language=review.language,
            sentiment=result.overall_sentiment if result else None,
            confidence=result.confidence if result else None,
        )
        for review, dataset_name, result in records
    ]
    return ReviewPage(
        items=items,
        total=int(total),
        page=page,
        page_size=page_size,
        pages=(int(total) + page_size - 1) // page_size,
    )


@router.get("/workspaces/{workspace_id}/analytics/eda", response_model=EDASummary)
def analytics_eda(
    workspace_id: UUID,
    dataset_id: UUID | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> EDASummary:
    _owned_workspace(db, workspace_id, user)
    _check_dataset_scope(db, workspace_id, dataset_id)
    return get_eda_summary(db, workspace_id, dataset_id)


@router.get("/workspaces/{workspace_id}/analytics/churn", response_model=ChurnPredictionSummary)
def analytics_churn(
    workspace_id: UUID,
    dataset_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ChurnPredictionSummary:
    _owned_workspace(db, workspace_id, user)
    _check_dataset_scope(db, workspace_id, dataset_id)
    return get_churn_predictions(db, workspace_id, dataset_id, limit)
