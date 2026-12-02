"""Background analysis jobs and prediction results."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import TimestampMixin


class AnalysisJob(TimestampMixin, Base):
    __tablename__ = "analysis_jobs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    dataset_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_reviews: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_reviews: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    dataset: Mapped["Dataset"] = relationship(back_populates="analysis_jobs")

    __table_args__ = (
        Index("ix_analysis_jobs_dataset_created", "dataset_id", "created_at"),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_analysis_jobs_status",
        ),
        CheckConstraint("progress >= 0 AND progress <= 100", name="ck_analysis_jobs_progress"),
        CheckConstraint("total_reviews >= 0", name="ck_analysis_jobs_total_nonnegative"),
        CheckConstraint(
            "processed_reviews >= 0 AND processed_reviews <= total_reviews",
            name="ck_analysis_jobs_processed_range",
        ),
    )


class SentimentResult(TimestampMixin, Base):
    __tablename__ = "sentiment_results"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    review_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("reviews.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    overall_sentiment: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(100))

    review: Mapped["Review"] = relationship(back_populates="sentiment_result")

    __table_args__ = (
        CheckConstraint(
            "overall_sentiment IN ('positive', 'negative', 'neutral', 'unknown')",
            name="ck_sentiment_results_label",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_sentiment_results_confidence",
        ),
    )


class AspectResult(TimestampMixin, Base):
    __tablename__ = "aspect_results"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    review_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True
    )
    aspect_name: Mapped[str] = mapped_column(String(100), nullable=False)
    sentiment: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    evidence_text: Mapped[str | None] = mapped_column(Text)

    review: Mapped["Review"] = relationship(back_populates="aspect_results")

    __table_args__ = (
        Index("ix_aspect_results_aspect_sentiment", "aspect_name", "sentiment"),
        CheckConstraint(
            "sentiment IN ('positive', 'negative', 'neutral', 'unknown')",
            name="ck_aspect_results_sentiment",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_aspect_results_confidence",
        ),
    )
