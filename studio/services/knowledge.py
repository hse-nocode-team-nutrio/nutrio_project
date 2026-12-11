import hashlib
import re
from pathlib import Path

from django.conf import settings


STOP = {"без", "где", "можно", "чего", "них", "что", "это", "такое", "такой", "чем", "как", "мой", "моих", "для", "про", "или", "при", "сколько", "есть", "мне", "так", "какие", "каких", "расскажи", "почему", "зачем", "между"}


def terms(text):
    text = text.casefold().replace("ё", "е")
    text = re.sub(r"[бвb]\s*-?\s*(\d{1,2})\b", r"b\1", text)
    text = re.sub(r"витамин[а-я]*\s+([асдеacdke])\b", lambda m: "vit" + m[1].translate(str.maketrans("асде", "acde")), text)
    return {w[:5] for w in re.findall(r"b\d+|[а-яa-z]{3,}", text)
            if w not in STOP and not w.startswith(("витамин", "продукт", "обычн", "содерж", "питан", "источник"))}


def index(root, include_cycle=False):
    for path in sorted(Path(root).glob("*.md")):
        if path.stem.casefold() in {"sources", "readme"} or (path.stem == "cycle_nutrition" and not include_cycle):
            continue
        raw = path.read_text(encoding="utf-8")
        header, _, body = raw.partition("\n\n")
        lines = header.splitlines()
        url = next((line.removeprefix("Источник: ") for line in lines if line.startswith("Источник: https://")), "")
        keywords = next((line.removeprefix("Ключевые слова: ") for line in lines if line.startswith("Ключевые слова: ")), "")
        if body.strip() and url:
            yield {"id": path.stem, "title": lines[0].lstrip("# "), "url": url,
                   "keywords": keywords, "version": hashlib.sha256(raw.encode()).hexdigest()[:10], "text": body.strip()}


def retrieve(question, root=None, *, include_cycle=False):
    words = terms(question)
    rows = list(index(root or settings.BASE_DIR / "knowledge-base", include_cycle))
    def score(row):
        topic = terms(row["title"]) | terms(row["keywords"])
        return 3 * len(words & topic) + len(words & terms(row["text"]))
    ranked = sorted(((score(row), row) for row in rows), key=lambda pair: -pair[0])
    # A specific title match outranks incidental mentions in adjacent topics.
    threshold = max(1, ranked[0][0] / 2) if ranked else 1
    return [row for value, row in ranked if value >= threshold][:3], bool(rows)
