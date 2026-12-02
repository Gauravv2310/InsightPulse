"""Uploaded datasets and normalized customer reviews."""

from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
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


class Dataset(TimestampMixin, Base):
    __tablename__ = "datasets"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="uploaded")

    workspace: Mapped["Workspace"] = relationship(back_populates="datasets")
    reviews: Mapped[list["Review"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan", passive_deletes=True
    )
    analysis_jobs: Mapped[list["AnalysisJob"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan", passive_deletes=True
    )
    conversations: Mapped[list["Conversation"]] = relationship(back_populates="dataset")

    __table_args__ = (
        CheckConstraint("row_count >= 0", name="ck_datasets_row_count_nonnegative"),
        CheckConstraint(
            "status IN ('uploaded', 'analyzing', 'complete', 'failed')",
            name="ck_datasets_status",
        ),
    )


class Review(TimestampMixin, Base):
    __tablename__ = "reviews"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    dataset_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False
    )
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str | None] = mapped_column(Text)
    rating: Mapped[float | None] = mapped_column(Float)
    review_date: Mapped[date | None] = mapped_column(Date)
    product_identifier: Mapped[str | None] = mapped_column(String(255))
    language: Mapped[str | None] = mapped_column(String(16))

    dataset: Mapped[Dataset] = relationship(back_populates="reviews")
    sentiment_result: Mapped["SentimentResult | None"] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )
    aspect_results: Mapped[list["AspectResult"]] = relationship(
        back_populates="review", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_reviews_dataset_date", "dataset_id", "review_date"),
        CheckConstraint(
            "rating IS NULL OR (rating >= 0 AND rating <= 5)",
            name="ck_reviews_rating_range",
        ),
    )
