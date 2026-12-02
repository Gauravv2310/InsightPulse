"""Owner-scoped CSV and PDF reports."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.dataset import Dataset
from app.models.user import User, Workspace
from app.services.exports import create_reviews_csv, create_reviews_pdf

router = APIRouter(tags=["exports"])


def _owned_workspace(db: Session, workspace_id: UUID, user: User) -> Workspace:
    workspace = db.scalar(
        select(Workspace).where(Workspace.id == workspace_id, Workspace.owner_id == user.id)
    )
    if workspace is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return workspace


def _check_dataset(db: Session, workspace_id: UUID, dataset_id: UUID | None) -> None:
    if dataset_id is not None and db.scalar(
        select(Dataset.id).where(
            Dataset.id == dataset_id, Dataset.workspace_id == workspace_id
        )
    ) is None:
        raise HTTPException(status_code=404, detail="Dataset not found in this workspace")


@router.get("/workspaces/{workspace_id}/exports/reviews.csv")
def export_reviews_csv(
    workspace_id: UUID,
    dataset_id: UUID | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _owned_workspace(db, workspace_id, user)
    _check_dataset(db, workspace_id, dataset_id)
    content = create_reviews_csv(db, workspace_id, dataset_id)
    filename = f"insightpulse-reviews-{str(dataset_id)[:8] if dataset_id else str(workspace_id)[:8]}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/workspaces/{workspace_id}/exports/report.pdf")
def export_reviews_pdf(
    workspace_id: UUID,
    dataset_id: UUID | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    workspace = _owned_workspace(db, workspace_id, user)
    _check_dataset(db, workspace_id, dataset_id)
    content = create_reviews_pdf(db, workspace_id, workspace.name, dataset_id)
    filename = f"insightpulse-report-{str(dataset_id)[:8] if dataset_id else str(workspace_id)[:8]}.pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
