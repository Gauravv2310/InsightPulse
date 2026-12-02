"""Safe tabular file intake, validation, and review import operations."""

import csv
import io
import re
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4
from xml.etree.ElementTree import ParseError

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.dataset import Dataset, Review
from app.models.user import User, Workspace
from app.schemas.dataset import ColumnMapping

MAX_COLUMNS = 100
PREVIEW_ROWS = 5


class IntakeError(ValueError):
    """A user-correctable upload, mapping, or row validation error."""


class RowValidationError(IntakeError):
    def __init__(self, errors: list[dict[str, Any]]):
        self.errors = errors
        super().__init__("The file has invalid rows; no reviews were imported")


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value).strip()


def _validate_table(headers: list[str], rows: list[list[Any]], max_rows: int) -> None:
    if not headers or all(not _cell_text(header) for header in headers):
        raise IntakeError("The first row must contain column headers")
    if len(headers) > MAX_COLUMNS:
        raise IntakeError(f"Files may contain at most {MAX_COLUMNS} columns")
    cleaned = [_cell_text(header) for header in headers]
    if any(not header for header in cleaned):
        raise IntakeError("Column headers cannot be blank")
    if len({header.casefold() for header in cleaned}) != len(cleaned):
        raise IntakeError("Column names must be unique (ignoring letter case)")
    if not rows:
        raise IntakeError("The file contains no review rows")
    if len(rows) > max_rows:
        raise IntakeError(f"The file exceeds the {max_rows:,}-row limit")


def parse_tabular_file(content: bytes, extension: str, max_rows: int) -> tuple[list[str], list[list[Any]]]:
    """Read CSV or the first worksheet from XLSX, enforcing simple shape limits."""
    try:
        if extension == ".csv":
            text = content.decode("utf-8-sig")
            reader = csv.reader(io.StringIO(text, newline=""))
            table = [row for row in reader if any(cell.strip() for cell in row)]
        elif extension == ".xlsx":
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 50_000_000:
                    raise IntakeError("The expanded XLSX file exceeds the 50 MB safety limit")
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            try:
                sheet = workbook.active
                table = []
                for row in sheet.iter_rows(values_only=True):
                    table.append(list(row))
                    if len(table) > max_rows + 1:
                        raise IntakeError(f"The file exceeds the {max_rows:,}-row limit")
            finally:
                workbook.close()
            while table and not any(value is not None and _cell_text(value) for value in table[-1]):
                table.pop()
        else:
            raise IntakeError("Only .csv and .xlsx files are supported")
    except IntakeError:
        raise
    except (
        UnicodeDecodeError,
        csv.Error,
        zipfile.BadZipFile,
        InvalidFileException,
        ParseError,
        EOFError,
        OSError,
        ValueError,
    ) as exc:
        raise IntakeError("Could not read the file; use a valid UTF-8 CSV or XLSX workbook") from exc
    if not table:
        raise IntakeError("The file is empty")
    headers = [_cell_text(value) for value in table[0]]
    rows: list[list[Any]] = []
    for row_number, row in enumerate(table[1:], start=2):
        values = list(row)
        if not any(_cell_text(value) for value in values):
            continue
        if len(values) != len(headers):
            raise IntakeError(f"Row {row_number} has {len(values)} cells; expected {len(headers)}")
        rows.append(values)
        if len(rows) > max_rows:
            raise IntakeError(f"The file exceeds the {max_rows:,}-row limit")
    _validate_table(headers, rows, max_rows)
    return headers, rows


def suggest_mapping(headers: list[str]) -> dict[str, str | None]:
    choices = {
        "review_text": ("review", "review_text", "text", "comment", "feedback", "content"),
        "rating": ("rating", "stars", "score", "review_rating"),
        "review_date": ("review_date", "date", "created_at", "timestamp"),
        "product_identifier": ("product", "product_id", "product_name", "item", "sku"),
        "language": ("language", "lang", "locale"),
    }
    normalized = {re.sub(r"[\s-]+", "_", header.casefold().strip()): header for header in headers}
    result: dict[str, str | None] = {}
    for field, aliases in choices.items():
        result[field] = next((normalized[name] for name in aliases if name in normalized), None)
    return result


def save_upload(
    settings: Settings,
    user_id: UUID,
    workspace_id: UUID,
    filename: str,
    content: bytes,
) -> tuple[str, str]:
    """Persist an uploaded file under generated names, never the client path."""
    safe_name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    extension = Path(safe_name).suffix.lower()
    if extension not in {".csv", ".xlsx"}:
        raise IntakeError("Only .csv and .xlsx files are supported")
    if not content:
        raise IntakeError("The uploaded file is empty")
    if len(content) > settings.max_upload_bytes:
        raise IntakeError(f"The upload exceeds the {settings.max_upload_bytes:,}-byte limit")
    root = settings.upload_dir.resolve()
    directory = root / str(user_id) / str(workspace_id)
    directory.mkdir(parents=True, exist_ok=True)
    file_path = directory / f"{uuid4().hex}{extension}"
    file_path.write_bytes(content)
    return str(file_path), safe_name[:255]


def read_stored_upload(settings: Settings, dataset: Dataset) -> tuple[list[str], list[list[Any]]]:
    if dataset.storage_path.startswith("synthetic-demo://"):
        raise IntakeError("Synthetic demo data does not have an uploaded source file")
    root = settings.upload_dir.resolve()
    path = (Path.cwd() / dataset.storage_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise IntakeError("The stored dataset file is unavailable")
    content = path.read_bytes()
    extension = Path(dataset.filename).suffix.lower()
    return parse_tabular_file(content, extension, settings.max_dataset_rows)


def validate_rows(
    headers: list[str], rows: list[list[Any]], mapping: ColumnMapping
) -> list[dict[str, Any]]:
    fields = mapping.model_dump()
    unknown = [column for column in fields.values() if column is not None and column not in headers]
    if unknown:
        raise IntakeError(f"Mapped column(s) not found: {', '.join(unknown)}")
    indexes = {field: headers.index(column) if column else None for field, column in fields.items()}
    valid: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for row_number, row in enumerate(rows, start=2):
        values = {field: (row[index] if index is not None else None) for field, index in indexes.items()}
        text = _cell_text(values["review_text"])
        if not text:
            errors.append({"row": row_number, "field": "review_text", "message": "Review text is required"})
            continue
        review: dict[str, Any] = {"original_text": text, "normalized_text": re.sub(r"\s+", " ", text).strip()}
        row_errors: list[dict[str, Any]] = []
        raw_rating = _cell_text(values["rating"])
        if raw_rating:
            try:
                rating = float(raw_rating)
                if not 0 <= rating <= 5:
                    raise ValueError
                review["rating"] = rating
            except (ValueError, TypeError):
                row_errors.append({"row": row_number, "field": "rating", "message": "Rating must be a number from 0 to 5"})
        else:
            review["rating"] = None
        raw_date = values["review_date"]
        if raw_date in (None, ""):
            review["review_date"] = None
        elif isinstance(raw_date, datetime):
            review["review_date"] = raw_date.date()
        elif isinstance(raw_date, date):
            review["review_date"] = raw_date
        else:
            try:
                review["review_date"] = date.fromisoformat(_cell_text(raw_date)[:10])
            except ValueError:
                row_errors.append({"row": row_number, "field": "review_date", "message": "Date must use YYYY-MM-DD format"})
        product = _cell_text(values["product_identifier"]) or None
        language = _cell_text(values["language"]) or None
        if product and len(product) > 255:
            row_errors.append({"row": row_number, "field": "product_identifier", "message": "Product identifier must be 255 characters or fewer"})
        if language and len(language) > 16:
            row_errors.append({"row": row_number, "field": "language", "message": "Language must be 16 characters or fewer"})
        review["product_identifier"] = product
        review["language"] = language
        if row_errors:
            errors.extend(row_errors)
        else:
            valid.append(review)
    if errors:
        raise RowValidationError(errors[:100])
    return valid


def import_dataset_reviews(
    db: Session, dataset: Dataset, settings: Settings, mapping: ColumnMapping
) -> int:
    if dataset.row_count > 0:
        raise IntakeError("This dataset has already been imported")
    headers, rows = read_stored_upload(settings, dataset)
    reviews = validate_rows(headers, rows, mapping)
    dataset.reviews.extend(Review(**review) for review in reviews)
    dataset.row_count = len(reviews)
    db.commit()
    return len(reviews)


def create_demo_dataset(db: Session, workspace: Workspace) -> Dataset:
    """Create a small, deterministic dataset labeled as synthetic demo data."""
    existing = db.scalar(
        select(Dataset).where(
            Dataset.workspace_id == workspace.id,
            Dataset.storage_path == "synthetic-demo://v1",
        )
    )
    if existing:
        raise IntakeError("This workspace already has the synthetic demo dataset")
    sample_reviews = [
        ("The support team fixed my issue quickly and kept me informed.", 5.0, "support", "en"),
        ("Great quality, but delivery took longer than the estimate.", 3.0, "delivery", "en"),
        ("The app is easy to use and the checkout was smooth.", 5.0, "app", "en"),
        ("I waited 25 minutes for help and had to repeat my problem.", 1.0, "support", "en"),
        ("Good value for the price. Packaging could be better.", 4.0, "packaging", "en"),
        ("Product works as described; nothing special either way.", 3.0, "quality", "en"),
        ("The refund was processed without any hassle.", 5.0, "refund", "en"),
        ("Poor instructions made setup frustrating.", 2.0, "setup", "en"),
    ]
    dataset = Dataset(
        workspace_id=workspace.id,
        name="Synthetic demo reviews (v1)",
        filename="synthetic_demo_v1.csv",
        storage_path="synthetic-demo://v1",
        row_count=len(sample_reviews),
        status="uploaded",
    )
    dataset.reviews.extend(
        Review(
            original_text=text,
            normalized_text=re.sub(r"\s+", " ", text).strip(),
            rating=rating,
            product_identifier=product,
            language=language,
        )
        for text, rating, product, language in sample_reviews
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return dataset
