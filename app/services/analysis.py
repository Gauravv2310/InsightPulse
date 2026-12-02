"""Synchronous database pipeline for the deterministic baseline model."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ml.baseline import MODEL_NAME, MODEL_VERSION, analyze_review
from app.models.analysis import AnalysisJob, AspectResult, SentimentResult
from app.models.dataset import Dataset, Review
from app.models.user import Workspace

BATCH_SIZE = 100


class AnalysisConflict(ValueError):
    """Analysis cannot be started for this dataset in its current state."""


def run_dataset_analysis(db: Session, dataset: Dataset) -> AnalysisJob:
    reviews = list(
        db.scalars(select(Review).where(Review.dataset_id == dataset.id).order_by(Review.id))
    )
    if not reviews:
        raise AnalysisConflict("Import at least one review before running analysis")
    dataset = db.scalar(
        select(Dataset)
        .where(Dataset.id == dataset.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if dataset is None or dataset.status == "analyzing":
        raise AnalysisConflict("Analysis is already running for this dataset")

    now = datetime.now(timezone.utc)
    job = AnalysisJob(
        dataset_id=dataset.id,
        status="queued",
        progress=0,
        total_reviews=len(reviews),
        processed_reviews=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    job.status = "running"
    job.started_at = now
    dataset.status = "analyzing"
    db.commit()

    predictions = []
    try:
        for offset, review in enumerate(reviews, start=1):
            prediction = analyze_review(review.original_text, review.language)
            predictions.append((review, prediction))
            if offset % BATCH_SIZE == 0 or offset == len(reviews):
                job.processed_reviews = offset
                job.progress = int(offset * 100 / len(reviews))
                db.commit()

        review_ids = [review.id for review in reviews]
        db.execute(delete(AspectResult).where(AspectResult.review_id.in_(review_ids)))
        db.execute(delete(SentimentResult).where(SentimentResult.review_id.in_(review_ids)))
        for review, prediction in predictions:
            db.add(
                SentimentResult(
                    review_id=review.id,
                    overall_sentiment=prediction.sentiment,
                    confidence=prediction.confidence,
                    model_name=MODEL_NAME,
                    model_version=MODEL_VERSION,
                )
            )
            db.add_all(
                AspectResult(
                    review_id=review.id,
                    aspect_name=aspect.aspect_name,
                    sentiment=aspect.sentiment,
                    confidence=aspect.confidence,
                    evidence_text=aspect.evidence_text,
                )
                for aspect in prediction.aspects
            )
        job.status = "completed"
        job.progress = 100
        job.processed_reviews = len(reviews)
        job.completed_at = datetime.now(timezone.utc)
        dataset.status = "complete"
        db.commit()
        db.refresh(job)
        return job
    except Exception:
        db.rollback()
        failed_job = db.get(AnalysisJob, job.id)
        failed_dataset = db.get(Dataset, dataset.id)
        if failed_job:
            failed_job.status = "failed"
            failed_job.error_message = "Analysis failed; result records were not saved."
            failed_job.completed_at = datetime.now(timezone.utc)
        if failed_dataset:
            failed_dataset.status = "failed"
        db.commit()
        raise


def get_owned_job(db: Session, job_id: UUID, owner_id: UUID) -> AnalysisJob | None:
    return db.scalar(
        select(AnalysisJob)
        .join(Dataset, AnalysisJob.dataset_id == Dataset.id)
        .join(Workspace, Dataset.workspace_id == Workspace.id)
        .where(AnalysisJob.id == job_id, Workspace.owner_id == owner_id)
    )
