"""Fixed, separately labeled examples for smoke evaluation only."""

from collections import defaultdict

from app.ml.baseline import MODEL_NAME, MODEL_VERSION, analyze_review

# This is a small smoke-check set, not a representative benchmark.
LABELED_EVALUATION_EXAMPLES = (
    ("en", "The support team was helpful and quick.", "positive"),
    ("en", "The delivery was late and the package was damaged.", "negative"),
    ("en", "The app is easy and works perfectly.", "positive"),
    ("en", "The product is broken and customer service was rude.", "negative"),
    ("en", "The price is listed on the page.", "neutral"),
    ("en", "The packaging was clean and the product quality is great.", "positive"),
    ("es", "El servicio fue muy bueno y amable.", "positive"),
    ("es", "La entrega fue tarde y el producto roto.", "negative"),
    ("es", "La aplicacion es facil y funciona perfecto.", "positive"),
    ("es", "El precio es caro y el servicio malo.", "negative"),
    ("es", "El precio aparece en la pagina.", "neutral"),
    ("es", "El producto tiene embalaje limpio y buena calidad.", "positive"),
    ("hinglish", "Product bahut achha hai, quality mast hai.", "positive"),
    ("hinglish", "Delivery bahut late thi aur samaan bekar nikla.", "negative"),
    ("hinglish", "Price page par listed hai.", "neutral"),
)


def evaluate_baseline() -> dict:
    overall = {"correct": 0, "total": len(LABELED_EVALUATION_EXAMPLES)}
    by_language: dict[str, dict[str, int]] = defaultdict(lambda: {"correct": 0, "total": 0})
    for language, text, expected in LABELED_EVALUATION_EXAMPLES:
        predicted = analyze_review(text, language).sentiment
        by_language[language]["total"] += 1
        if predicted == expected:
            overall["correct"] += 1
            by_language[language]["correct"] += 1
    return {
        "model_name": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "evaluation_only": True,
        "notice": "Small fixed smoke-check set; not representative production accuracy. These examples are never imported as customer reviews.",
        "overall": {
            **overall,
            "accuracy": round(overall["correct"] / overall["total"], 4),
        },
        "by_language": {
            language: {
                **counts,
                "accuracy": round(counts["correct"] / counts["total"], 4),
            }
            for language, counts in sorted(by_language.items())
        },
    }
