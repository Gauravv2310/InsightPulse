"""Dataset upload, preview, mapping, validation, and demo-data routes."""

from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.dataset import Dataset
from app.models.user import User, Workspace
from app.schemas.dataset import (
    ColumnMapping,
    DatasetPreview,
    DatasetRead,
    DemoDatasetResult,
    ImportResult,
)
from app.services.datasets import (
    IntakeError,
    RowValidationError,
    create_demo_dataset,
    import_dataset_reviews,
    parse_tabular_file,
    read_stored_upload,
    save_upload,
    suggest_mapping,
)

router = APIRouter(tags=["datasets"])


def _owned_workspace(db: Session, workspace_id: UUID, user: User) -> Workspace:
    workspace = db.scalar(
        select(Workspace).where(Workspace.id == workspace_id, Workspace.owner_id == user.id)
    )
    if workspace is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return workspace


def _owned_dataset(db: Session, dataset_id: UUID, user: User) -> Dataset:
    dataset = db.scalar(
        select(Dataset)
        .join(Workspace, Dataset.workspace_id == Workspace.id)
        .where(Dataset.id == dataset_id, Workspace.owner_id == user.id)
    )
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return dataset


def _preview(dataset: Dataset, headers: list[str], rows: list[list[Any]]) -> DatasetPreview:
    preview_rows = [
        [value.isoformat() if hasattr(value, "isoformat") else value for value in row]
        for row in rows[:5]
    ]
    return DatasetPreview(
        dataset=dataset,
        columns=headers,
        preview_rows=preview_rows,
        suggested_mapping=suggest_mapping(headers),
    )


@router.post(
    "/workspaces/{workspace_id}/datasets",
    response_model=DatasetPreview,
    status_code=status.HTTP_201_CREATED,
)
async def upload_dataset(
    workspace_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> DatasetPreview:
    workspace = _owned_workspace(db, workspace_id, user)
    try:
        content = await file.read(settings.max_upload_bytes + 1)
    finally:
        await file.close()
    filename = file.filename or "upload"
    extension = Path(filename.replace("\\", "/")).suffix.lower()
    try:
        headers, rows = parse_tabular_file(content, extension, settings.max_dataset_rows)
        storage_path, safe_filename = save_upload(
            settings, user.id, workspace.id, filename, content
        )
    except IntakeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    dataset = Dataset(
        workspace_id=workspace.id,
        name=Path(safe_filename).stem[:200] or "Uploaded dataset",
        filename=safe_filename,
        storage_path=storage_path,
        row_count=0,
        status="uploaded",
    )
    try:
        db.add(dataset)
        db.commit()
        db.refresh(dataset)
    except Exception:
        db.rollback()
        Path(storage_path).unlink(missing_ok=True)
        raise
    return _preview(dataset, headers, rows)


@router.get("/workspaces/{workspace_id}/datasets", response_model=list[DatasetRead])
def list_datasets(
    workspace_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Dataset]:
    _owned_workspace(db, workspace_id, user)
    return list(
        db.scalars(
            select(Dataset)
            .where(Dataset.workspace_id == workspace_id)
            .order_by(Dataset.created_at)
        )
    )


@router.post(
    "/workspaces/{workspace_id}/datasets/demo",
    response_model=DemoDatasetResult,
    status_code=status.HTTP_201_CREATED,
)
def create_demo(
    workspace_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DemoDatasetResult:
    workspace = _owned_workspace(db, workspace_id, user)
    try:
        dataset = create_demo_dataset(db, workspace)
    except IntakeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return DemoDatasetResult(
        dataset=DatasetRead.model_validate(dataset),
        notice="Synthetic demo reviews are illustrative only and are not customer data or model-evaluation data.",
    )


@router.get("/datasets/{dataset_id}/preview", response_model=DatasetPreview)
def preview_dataset(
    dataset_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> DatasetPreview:
    dataset = _owned_dataset(db, dataset_id, user)
    try:
        headers, rows = read_stored_upload(settings, dataset)
    except IntakeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _preview(dataset, headers, rows)


@router.post("/datasets/{dataset_id}/import", response_model=ImportResult)
def import_dataset(
    dataset_id: UUID,
    mapping: ColumnMapping,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ImportResult:
    dataset = _owned_dataset(db, dataset_id, user)
    try:
        imported = import_dataset_reviews(db, dataset, settings, mapping)
    except RowValidationError as exc:
        raise HTTPException(status_code=422, detail={"message": str(exc), "errors": exc.errors}) from exc
    except IntakeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ImportResult(dataset_id=dataset.id, imported_rows=imported, status=dataset.status)


@router.delete("/datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(
    dataset_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> None:
    dataset = _owned_dataset(db, dataset_id, user)
    storage_path = dataset.storage_path
    try:
        db.delete(dataset)
        db.commit()
    except Exception:
        db.rollback()
        raise
    Path(storage_path).unlink(missing_ok=True)
