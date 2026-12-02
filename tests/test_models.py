import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models import Dataset, Review, User, Workspace


def test_core_records_persist_and_duplicate_review_text_is_allowed() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session, session.begin():
        user = User(name="Test User", email="test@example.com", password_hash="test-hash")
        workspace = Workspace(name="Cafe", owner=user)
        dataset = Dataset(
            name="April reviews",
            filename="reviews.csv",
            storage_path="uploads/reviews.csv",
            workspace=workspace,
        )
        dataset.reviews.extend(
            [
                Review(original_text="Great coffee", dataset=dataset),
                Review(original_text="Great coffee", dataset=dataset),
            ]
        )
        session.add(user)

    with Session(engine) as session:
        saved_reviews = session.scalars(select(Review)).all()
        assert len(saved_reviews) == 2
        assert {review.dataset.name for review in saved_reviews} == {"April reviews"}
        dataset_id = saved_reviews[0].dataset_id

    with Session(engine) as session:
        session.add(Review(dataset_id=dataset_id, original_text="Invalid rating", rating=8))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

    Base.metadata.drop_all(engine)
    engine.dispose()
