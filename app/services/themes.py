"""Discover recurring language without a predefined business taxonomy."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analysis import SentimentResult
from app.models.dataset import Dataset, Review
from app.schemas.assistant import CitationRead

# Function words and generic sentiment words carry little information about a topic.
STOP = set("""
a an the and but or if for in to on of from by with at was were is are be been
this that it our my your their there they he she we i me us you all so too very
really just also had has have did do would will can could should get got no
as out when then than after before again some one about much more most
good great bad poor excellent terrible amazing awful experience customer customers
review reviews feedback el la los las de que en un una y es muy fue por para
hai tha thi aur ka ki ke bahut
""".split())
WORDS = re.compile(r"[^\W\d_][\w\u0900-\u097f'-]*", re.UNICODE)


def terms(text: str) -> set[str]:
    return {w for w in WORDS.findall(text.casefold()) if w not in STOP and len(w) > 1}


def phrases(text: str) -> set[str]:
    result = set()
    for clause in re.split(r"[.!?,;:\n]", text.casefold()):
        words = WORDS.findall(clause)
        for i, word in enumerate(words):
            if word in STOP or len(word) < 2 or len(word) > 45:
                continue
            result.add(word)
            if i and words[i-1] not in STOP and 1 < len(words[i-1]) <= 45:
                result.add(words[i-1] + " " + word)
    return result


@dataclass
class Evidence:
    themes: dict[str, list[dict]]
    samples: dict[str, list[CitationRead]]


def discover(db: Session, workspace_id: UUID, dataset_id: UUID | None,
             focus: set[str] | None = None) -> Evidence:
    stmt = (select(Review.id, Review.dataset_id, Dataset.name, Review.original_text,
                   SentimentResult.overall_sentiment)
            .join(Dataset, Review.dataset_id == Dataset.id)
            .join(SentimentResult, SentimentResult.review_id == Review.id)
            .where(Dataset.workspace_id == workspace_id)
            .order_by(Review.review_date.desc().nullslast(), Review.id))
    if dataset_id is not None:
        stmt = stmt.where(Review.dataset_id == dataset_id)

    counts = defaultdict(Counter)
    totals = Counter()
    rows = defaultdict(list)
    for rid, did, name, text, label in db.execute(stmt):
        if label == "unknown" or (focus and not terms(text).intersection(focus)):
            continue
        keys = phrases(text)
        counts[label].update(keys)
        totals.update(keys)
        rows[label].append((rid, did, name, text))

    themes, samples = {}, {}
    for label, group in rows.items():
        freq = counts[label]
        # Count a phrase once per review. Discount phrases common to other sentiments.
        ranked = sorted((k for k in freq if freq[k] >= 2), key=lambda k: (
            -freq[k] ** 2 / totals[k], -len(k.split()), k))
        selected = []
        covered = set()
        for key in ranked:
            if covered.intersection(key.split()):
                continue
            selected.append({"phrase": key, "count": freq[key]})
            covered.update(key.split())
            if len(selected) == 4:
                break
        themes[label] = selected
        examples = []
        seen = set()
        # Sample each prominent phrase before filling remaining slots with distinct reviews.
        for theme in [*selected, None]:
            for rid, did, name, text in group:
                if len(examples) == 4:
                    break
                normalized = " ".join(text.casefold().split())
                if normalized in seen:
                    continue
                if theme and theme["phrase"] not in phrases(text):
                    continue
                match_terms = [theme["phrase"]] if theme else sorted(focus or ())
                pos = min((text.casefold().find(t) for t in match_terms if t in text.casefold()), default=0)
                start = max(0, pos - 120)
                examples.append(CitationRead(
                    review_id=rid, dataset_id=did, dataset_name=name, quote=text[start:start+400],
                    sentiment=label, aspects=[],
                ))
                seen.add(normalized)
                if theme:
                    break
        samples[label] = examples
    return Evidence(themes, samples)
