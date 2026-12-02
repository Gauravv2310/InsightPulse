"""Small transparent lexicon baseline for English and Spanish reviews."""

import re
import unicodedata
from dataclasses import dataclass

MODEL_NAME = "insightpulse-lexicon-baseline"
MODEL_VERSION = "1.0"

LEXICONS = {
    "en": {
        "positive": {"good", "great", "excellent", "love", "loved", "helpful", "fast", "quick", "easy", "quality", "perfect", "friendly", "smooth", "recommend", "reliable", "clean", "value", "comfortable", "solved", "resolved", "amazing", "happy"},
        "negative": {"bad", "terrible", "poor", "hate", "slow", "late", "broken", "unhelpful", "difficult", "issue", "problem", "expensive", "dirty", "frustrating", "disappointed", "delay", "damaged", "confusing", "wait", "rude", "awful", "worst"},
        "negators": {"not", "never", "no", "cannot", "cant", "didnt", "isnt", "wasnt", "hardly"},
    },
    "es": {
        "positive": {"bueno", "buena", "buenos", "buenas", "excelente", "genial", "encanta", "encanto", "rapido", "rapida", "facil", "calidad", "perfecto", "perfecta", "amable", "suave", "recomiendo", "limpio", "limpia", "valor", "feliz", "resuelto"},
        "negative": {"malo", "mala", "malos", "malas", "terrible", "lento", "lenta", "tarde", "roto", "rota", "inutil", "dificil", "problema", "caro", "cara", "sucio", "sucia", "frustrante", "decepcionado", "demora", "danado", "confuso", "grosero", "pesimo"},
        "negators": {"no", "nunca", "jamas", "tampoco"},
    },
}

ASPECTS = {
    "service": {"en": {"support", "service", "staff", "agent", "help", "team"}, "es": {"atencion", "servicio", "personal", "agente", "ayuda", "equipo"}},
    "delivery": {"en": {"delivery", "shipping", "arrived", "shipment"}, "es": {"entrega", "envio", "reparto", "llego"}},
    "quality": {"en": {"quality", "product", "broken", "works"}, "es": {"calidad", "producto", "funciona", "roto", "rota"}},
    "price": {"en": {"price", "cost", "expensive", "cheap", "value"}, "es": {"precio", "costo", "caro", "cara", "barato", "barata", "valor"}},
    "usability": {"en": {"app", "website", "interface", "easy", "difficult", "setup", "login"}, "es": {"aplicacion", "sitio", "interfaz", "facil", "dificil", "configuracion", "acceso"}},
    "packaging": {"en": {"packaging", "package", "box"}, "es": {"embalaje", "paquete", "caja"}},
}

NEGATION_WINDOW = 3


@dataclass(frozen=True)
class AspectPrediction:
    aspect_name: str
    sentiment: str
    confidence: float
    evidence_text: str


@dataclass(frozen=True)
class ReviewPrediction:
    language: str
    sentiment: str
    confidence: float | None
    aspects: tuple[AspectPrediction, ...]


def normalize_token(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def tokenize(text: str) -> list[str]:
    return [normalize_token(token) for token in re.findall(r"[\w']+", text, flags=re.UNICODE)]


def detect_language(text: str, declared_language: str | None = None) -> str:
    if declared_language and declared_language.strip():
        code = declared_language.strip().casefold().replace("_", "-").split("-")[0]
        return code if code in LEXICONS else "unknown"
    tokens = set(tokenize(text))
    spanish_markers = {"el", "la", "los", "las", "pero", "muy", "con", "para", "gracias", "bueno", "buena", "malo", "mala", "entrega", "servicio"}
    return "es" if tokens.intersection(spanish_markers) else "en"


def _score(tokens: list[str], language: str) -> tuple[int, int]:
    lexicon = LEXICONS[language]
    positive = negative = 0
    for index, token in enumerate(tokens):
        polarity = 1 if token in lexicon["positive"] else -1 if token in lexicon["negative"] else 0
        if polarity == 0:
            continue
        prior = tokens[max(0, index - NEGATION_WINDOW):index]
        if sum(item in lexicon["negators"] for item in prior) % 2:
            polarity *= -1
        if polarity > 0:
            positive += 1
        else:
            negative += 1
    return positive, negative


def _label_and_confidence(positive: int, negative: int) -> tuple[str, float]:
    if positive == negative:
        return "neutral", 0.55
    label = "positive" if positive > negative else "negative"
    total = positive + negative
    confidence = min(0.97, 0.55 + 0.08 * min(total, 3) + 0.12 * abs(positive - negative) / total)
    return label, round(confidence, 3)


def analyze_review(text: str, declared_language: str | None = None) -> ReviewPrediction:
    language = detect_language(text, declared_language)
    if language not in LEXICONS:
        return ReviewPrediction(language="unknown", sentiment="unknown", confidence=None, aspects=())
    tokens = tokenize(text)
    positive, negative = _score(tokens, language)
    sentiment, confidence = _label_and_confidence(positive, negative)

    aspect_predictions: list[AspectPrediction] = []
    sentences = [segment.strip() for segment in re.split(r"(?<=[.!?])\s+", text) if segment.strip()]
    for aspect_name, aliases in ASPECTS.items():
        aspect_sentences = [
            segment for segment in sentences
            if set(tokenize(segment)).intersection(aliases[language])
        ]
        if not aspect_sentences:
            continue
        evidence = " ".join(aspect_sentences)[:500]
        aspect_tokens = tokenize(evidence)
        aspect_positive, aspect_negative = _score(aspect_tokens, language)
        aspect_label, aspect_confidence = _label_and_confidence(aspect_positive, aspect_negative)
        aspect_predictions.append(
            AspectPrediction(aspect_name, aspect_label, aspect_confidence, evidence)
        )
    return ReviewPrediction(language, sentiment, confidence, tuple(aspect_predictions))
