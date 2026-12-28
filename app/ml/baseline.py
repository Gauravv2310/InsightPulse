"""Transformer sentiment inference plus lightweight aspect evidence extraction."""

import logging
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from app.core.config import get_settings

MODEL_NAME = "airzipm/sentiment-analysis-muril-v2"
MODEL_VERSION = "v2"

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

HINGLISH_MARKERS = {
    "acha", "accha", "achha", "bahut", "bohot", "bilkul", "bekar", "bakwas",
    "badiya", "badhiya", "sahi", "kharaab", "kharab", "nahi", "nahin", "nhi",
    "hai", "tha", "thi", "mera", "meri", "mujhe", "apka", "aapka",
    "paisa", "paise", "seva", "samaan", "sundar", "mast", "ghatiya", "pasand",
}
HINGLISH_NEGATORS = {"nahi", "nahin", "nhi", "mat"}
HINGLISH_POSITIVE = {
    "acha", "accha", "achha", "badiya", "badhiya", "sahi", "mast", "sundar", "pasand",
}
HINGLISH_NEGATIVE = {"bekar", "bakwas", "kharaab", "kharab", "ghatiya", "bura", "buri"}

ASPECTS = {
    "service": {"en": {"support", "service", "staff", "agent", "help", "team"}, "es": {"atencion", "servicio", "personal", "agente", "ayuda", "equipo"}, "hinglish": {"service", "support", "seva", "staff", "help"}},
    "delivery": {"en": {"delivery", "shipping", "arrived", "shipment"}, "es": {"entrega", "envio", "reparto", "llego"}},
    "quality": {"en": {"quality", "product", "broken", "works"}, "es": {"calidad", "producto", "funciona", "roto", "rota"}, "hinglish": {"quality", "product", "samaan", "maal"}},
    "price": {"en": {"price", "cost", "expensive", "cheap", "value"}, "es": {"precio", "costo", "caro", "cara", "barato", "barata", "valor"}, "hinglish": {"price", "cost", "paisa", "paise", "mehenga", "sasta"}},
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
    model_name: str
    model_version: str


def normalize_token(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def tokenize(text: str) -> list[str]:
    return [normalize_token(token) for token in re.findall(r"[\w']+", text, flags=re.UNICODE)]


def detect_language(text: str, declared_language: str | None = None) -> str:
    if declared_language and declared_language.strip():
        declared = declared_language.strip().casefold().replace("_", "-")
        code = declared.split("-")[0]
        if declared == "hi-latn" or code == "hinglish":
            return "hinglish"
        if code in {"hi", "hin"}:
            return "hi"
        return code if code in LEXICONS else "unknown"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    tokens = set(tokenize(text))
    spanish_markers = {"el", "la", "los", "las", "pero", "muy", "con", "para", "gracias", "bueno", "buena", "malo", "mala", "entrega", "servicio"}
    if tokens.intersection(HINGLISH_MARKERS):
        return "hinglish"
    return "es" if tokens.intersection(spanish_markers) else "en"


@lru_cache(maxsize=1)
def _sentiment_pipeline():
    """Load the model once; Transformers downloads it on first use."""
    try:
        from transformers import pipeline
        return pipeline("text-classification", model=get_settings().sentiment_model,
                        truncation=True, max_length=128)
    # Transformers may raise AttributeError when only the config is cached.
    except (ImportError, OSError, RuntimeError, ValueError, AttributeError) as exc:
        logging.getLogger(__name__).warning("Sentiment model unavailable: %s", exc)
        return None


def _transformer_prediction(text: str) -> tuple[str, float]:
    classifier = _sentiment_pipeline()
    if classifier is None:
        raise RuntimeError("Sentiment model unavailable. Install the model and restart the API.")
    output = classifier(text[:4000])[0]
    raw_label = str(output["label"]).casefold()
    label = next((name for name in ("positive", "negative", "neutral") if name in raw_label), None)
    if label is None and raw_label.startswith("label_"):
        # Model card class order: negative, neutral, positive.
        label = {"label_0": "negative", "label_1": "neutral", "label_2": "positive"}.get(raw_label)
    if label is None:
        raise RuntimeError(f"Unsupported sentiment label returned by model: {output['label']}")
    return label, round(float(output["score"]), 3)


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
    if language not in LEXICONS and language not in {"hinglish", "hi"}:
        return ReviewPrediction(language="unknown", sentiment="unknown", confidence=None, aspects=(), model_name="unsupported-language", model_version="1.0")
    tokens = tokenize(text)
    if language == "hinglish":
        positive = sum(token in HINGLISH_POSITIVE for token in tokens)
        negative = sum(token in HINGLISH_NEGATIVE for token in tokens)
        for index, token in enumerate(tokens):
            if token in HINGLISH_POSITIVE | HINGLISH_NEGATIVE:
                prior = set(tokens[max(0, index - NEGATION_WINDOW):index])
                if prior & HINGLISH_NEGATORS:
                    if token in HINGLISH_POSITIVE:
                        positive -= 1
                        negative += 1
                    else:
                        negative -= 1
                        positive += 1
        sentiment, confidence = _label_and_confidence(positive, negative)
        prediction_model, prediction_version = "insightpulse-hinglish-lexicon", "1.0"
    elif language == "es":
        positive, negative = _score(tokens, language)
        sentiment, confidence = _label_and_confidence(positive, negative)
        prediction_model, prediction_version = "insightpulse-spanish-lexicon", "1.0"
    elif language == "en":
        positive, negative = _score(tokens, language)
        if (positive == 0 and negative == 0) or _sentiment_pipeline() is None:
            sentiment, confidence = _label_and_confidence(positive, negative)
            prediction_model, prediction_version = "insightpulse-en-lexicon", "1.0"
        else:
            sentiment, confidence = _transformer_prediction(text)
            prediction_model, prediction_version = get_settings().sentiment_model, MODEL_VERSION
    else:
        sentiment, confidence = _transformer_prediction(text)
        prediction_model, prediction_version = get_settings().sentiment_model, MODEL_VERSION

    aspect_predictions: list[AspectPrediction] = []
    sentences = [segment.strip() for segment in re.split(r"(?<=[.!?])\s+", text) if segment.strip()]
    for aspect_name, aliases in ASPECTS.items():
        aspect_sentences = [
            segment for segment in sentences
            if set(tokenize(segment)).intersection(aliases.get(language, aliases.get("en", set())))
        ]
        if not aspect_sentences:
            continue
        evidence = " ".join(aspect_sentences)[:500]
        aspect_tokens = tokenize(evidence)
        if language in {"hinglish", "hi"}:
            aspect_positive = sum(token in HINGLISH_POSITIVE for token in aspect_tokens)
            aspect_negative = sum(token in HINGLISH_NEGATIVE for token in aspect_tokens)
            for index, token in enumerate(aspect_tokens):
                if token in HINGLISH_POSITIVE | HINGLISH_NEGATIVE and set(aspect_tokens[max(0, index - NEGATION_WINDOW):index]) & HINGLISH_NEGATORS:
                    if token in HINGLISH_POSITIVE:
                        aspect_positive -= 1
                        aspect_negative += 1
                    else:
                        aspect_negative -= 1
                        aspect_positive += 1
        else:
            aspect_positive, aspect_negative = _score(aspect_tokens, language)
        aspect_label, aspect_confidence = _label_and_confidence(aspect_positive, aspect_negative)
        aspect_predictions.append(
            AspectPrediction(aspect_name, aspect_label, aspect_confidence, evidence)
        )
    return ReviewPrediction(language, sentiment, confidence, tuple(aspect_predictions), prediction_model, prediction_version)
