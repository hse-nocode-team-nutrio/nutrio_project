import hashlib
import re
from pathlib import Path

from django.conf import settings


def terms(text):
    return {s[:5] for s in re.findall(r"[а-яёa-z0-9]{3,}", text.casefold())}


def index(root, include_cycle=False):
    rows = []
    for path in sorted(Path(root).glob("*.md")):
        if path.stem.casefold() in {"sources", "readme"}:
            continue
        if path.stem == "cycle_nutrition" and not include_cycle:
            continue
        raw = path.read_text(encoding="utf-8")
        version = hashlib.sha256(raw.encode()).hexdigest()[:10]
        for i, paragraph in enumerate(re.split(r"\n\s*\n", raw)):
            if paragraph.strip().startswith("#") and "\n" not in paragraph.strip():
                continue
            for offset in range(0, len(paragraph), 900):
                excerpt = paragraph[offset : offset + 900].strip()
                if excerpt:
                    rows.append(
                        {
                            "id": f"{path.name}#{i + 1}.{offset // 900 + 1}",
                            "version": version,
                            "text": excerpt,
                        }
                    )
    return rows


def retrieve(question, root=None, *, include_cycle=False):
    tokens = terms(question)
    rows = index(root or settings.BASE_DIR / "knowledge-base", include_cycle)
    if not rows:
        return [], False
    ranked = sorted(((len(tokens & terms(r["text"])), r) for r in rows), key=lambda x: -x[0])
    return [row for score, row in ranked if score][:4], True
