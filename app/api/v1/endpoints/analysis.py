"""Authenticated analysis jobs, stored results, and offline evaluation."""

from collections import defaultdict
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.ml.baseline import detect_language
from app.ml.evaluation import evaluate_baseline
from app.models.analysis import AnalysisJob, AspectResult, SentimentResult
from app.models.dataset import Dataset, Review
from app.models.user import User, Workspace
from app.schemas.analysis import (
    AnalysisJobRead,
    AspectRead,
    EvaluationRead,
    ReviewAnalysisRead,
)
from app.services.analysis import AnalysisConflict, get_owned_job, run_dataset_analysis

router = APIRouter(tags=["analysis"])


def _owned_dataset(db: Session, dataset_id: UUID, user: User) -> Dataset:
    dataset = db.scalar(
        select(Dataset)
        .join(Workspace, Dataset.workspace_id == Workspace.id)
        .where(Dataset.id == dataset_id, Workspace.owner_id == user.id)
    )
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return dataset


@router.post("/datasets/{dataset_id}/analysis", response_model=AnalysisJobRead)
def analyze_dataset(
    dataset_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AnalysisJob:
    dataset = _owned_dataset(db, dataset_id, user)
    try:
        return run_dataset_analysis(db, dataset)
    except AnalysisConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/analysis/jobs/{job_id}", response_model=AnalysisJobRead)
def get_analysis_job(
    job_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AnalysisJob:
    job = get_owned_job(db, job_id, user.id)
    if job is None:
        raise HTTPException(status_code=404, detail="Analysis job not found")
    return job


@router.get("/datasets/{dataset_id}/analysis-results", response_model=list[ReviewAnalysisRead])
def list_analysis_results(
    dataset_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ReviewAnalysisRead]:
    _owned_dataset(db, dataset_id, user)
    pairs = db.execute(
        select(Review, SentimentResult)
        .join(SentimentResult, SentimentResult.review_id == Review.id)
        .where(Review.dataset_id == dataset_id)
        .order_by(Review.id)
        .offset(offset)
        .limit(limit)
    ).all()
    review_ids = [review.id for review, _ in pairs]
    aspect_map: dict[UUID, list[AspectRead]] = defaultdict(list)
    if review_ids:
        aspects = db.scalars(
            select(AspectResult)
            .where(AspectResult.review_id.in_(review_ids))
            .order_by(AspectResult.aspect_name)
        )
        for aspect in aspects:
            aspect_map[aspect.review_id].append(
                AspectRead(
                    aspect_name=aspect.aspect_name,
                    sentiment=aspect.sentiment,
                    confidence=aspect.confidence,
                    evidence_text=aspect.evidence_text,
                )
            )
    return [
        ReviewAnalysisRead(
            model_name=result.model_name,
            model_version=result.model_version,
            review_id=review.id,
            text=review.original_text,
            language=detect_language(review.original_text, review.language),
            sentiment=result.overall_sentiment,
            confidence=result.confidence,
            aspects=aspect_map[review.id],
        )
        for review, result in pairs
    ]


@router.get("/analysis/evaluation", response_model=EvaluationRead)
def evaluate_analysis_baseline(user: User = Depends(get_current_user)) -> dict:
    del user  # Evaluation is authenticated but independent of all user datasets.
    return evaluate_baseline()
