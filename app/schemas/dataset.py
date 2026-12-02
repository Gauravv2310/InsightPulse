"""Dataset intake request and response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DatasetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    name: str
    filename: str
    row_count: int
    status: str
    created_at: datetime


class DatasetPreview(BaseModel):
    dataset: DatasetRead
    columns: list[str]
    preview_rows: list[list[str | int | float | bool | None]]
    suggested_mapping: dict[str, str | None]


class ColumnMapping(BaseModel):
    review_text: str = Field(min_length=1, max_length=255)
    rating: str | None = Field(default=None, max_length=255)
    review_date: str | None = Field(default=None, max_length=255)
    product_identifier: str | None = Field(default=None, max_length=255)
    language: str | None = Field(default=None, max_length=255)


class ImportResult(BaseModel):
    dataset_id: UUID
    imported_rows: int
    status: str


class DemoDatasetResult(BaseModel):
    dataset: DatasetRead
    notice: str
