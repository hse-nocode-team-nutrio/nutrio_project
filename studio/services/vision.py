"""Распознавание еды по фото через внешний Vision-сервис.

Используется OpenAI-совместимый формат «chat completions»: его понимают
OpenRouter, Yandex AI Studio и многие другие сервисы. Поэтому сервис
меняется только переменными окружения, без правки кода:

    PHOTO_API_URL  — адрес, например https://openrouter.ai/api/v1/chat/completions
    PHOTO_API_KEY  — ключ доступа, обязателен (передаётся как «Authorization: Bearer ...»)
    PHOTO_MODEL    — модель, которая умеет работать с изображениями
    PHOTO_TIMEOUT  — необязательно, сколько секунд ждать ответа (по умолчанию 60)

Подробная инструкция: docs/photo-recognition.md
"""

import base64
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from studio.services.common import Problem

NOT_CONFIGURED = "ИИ-сервис пока не подключён. Проверьте PHOTO_API_URL, PHOTO_API_KEY и PHOTO_MODEL."
MAX_RESPONSE = 512_000

SYSTEM_PROMPT = """Ты — помощник приложения для подсчёта калорий. Тебе присылают фотографию.
Определи, есть ли на ней еда, и оцени блюдо. Ответь ТОЛЬКО одним JSON-объектом без пояснений
и без markdown. Строго такая структура:

{
  "isFood": true,
  "dishName": "Название блюда по-русски",
  "estimated": true,
  "warnings": ["Короткие предупреждения по-русски, например: вес оценён приблизительно"],
  "totalWeightG": 350,
  "calories": 520,
  "proteinG": 30,
  "fatG": 18,
  "carbsG": 55,
  "ingredients": [
    {"name": "Ингредиент по-русски", "foodId": null, "weightG": 150,
     "calories": 200, "proteinG": 10, "fatG": 5, "carbsG": 30}
  ]
}

Правила:
- isFood и estimated — только true или false.
- Все числа — обычные числа (не строки), без единиц измерения; неизвестное значение — null.
- Калории и БЖУ указывай для указанного веса, а не на 100 г.
- foodId всегда null.
- Если еды на фото нет: isFood=false, dishName="", ingredients=[], warnings=[],
  все числа null.
"""

USER_PROMPT = "Распознай еду на фотографии и верни JSON по схеме."


def _settings():
    url = os.getenv("PHOTO_API_URL", "").strip()
    key = os.getenv("PHOTO_API_KEY", "").strip()
    model = os.getenv("PHOTO_MODEL", "").strip()
    # Все реальные сервисы требуют ключ, поэтому без любой из трёх
    # переменных считаем распознавание неподключённым.
    if not url or not model or not key:
        raise Problem(NOT_CONFIGURED, 503)
    if not url.startswith("https://"):
        raise Problem("Адрес сервиса распознавания должен начинаться с https://.", 503)
    try:
        timeout = float(os.getenv("PHOTO_TIMEOUT", "") or 60)
    except ValueError:
        timeout = 60.0
    return url, key, model, timeout


def build_payload(image: bytes, model: str, system_prompt=SYSTEM_PROMPT, user_prompt=USER_PROMPT) -> dict:
    """Тело запроса в OpenAI-совместимом формате. image — JPEG из photo.clean_photo()."""
    data_uri = "data:image/jpeg;base64," + base64.b64encode(image).decode("ascii")
    return {
        "model": model,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            },
        ],
    }


def parse_answer(reply) -> dict:
    """Достаёт JSON распознавания из ответа сервиса (choices[0].message.content)."""
    try:
        content = reply["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise Problem("Сервис распознавания вернул ответ неожиданного формата.", 502)
    if isinstance(content, list):  # некоторые сервисы отдают список частей
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    if not isinstance(content, str):
        raise Problem("Сервис распознавания вернул ответ неожиданного формата.", 502)
    text = content.strip()
    # Модели иногда оборачивают JSON в ```json ... ``` или добавляют слова вокруг.
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        result = json.loads(text)
    except ValueError:
        raise Problem("Сервис распознавания вернул некорректный JSON.", 502)
    if not isinstance(result, dict):
        raise Problem("Сервис распознавания вернул некорректный JSON.", 502)
    return result


def recognize_image(image: bytes, *, system_prompt=SYSTEM_PROMPT, user_prompt=USER_PROMPT) -> dict:
    """Отправляет фото во внешний сервис и возвращает словарь для photo.validate_result()."""
    url, key, model, timeout = _settings()
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": f"Bearer {key}",
    }
    request = Request(
        url,
        data=json.dumps(build_payload(image, model, system_prompt, user_prompt), ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE + 1)
    except HTTPError as error:
        if error.code == 429:
            raise Problem("Превышен лимит запросов к сервису распознавания. Попробуйте позже.", 429)
        if error.code in (401, 403):
            try:
                details = error.read(2000).decode("utf-8", "replace").lower()
            except Exception:
                details = ""
            if "region" in details or "location" in details or "country" in details:
                raise Problem("Сервис распознавания недоступен из региона сервера.", 502)
            raise Problem("Сервис распознавания отклонил ключ доступа. Проверьте PHOTO_API_KEY.", 502)
        raise Problem("Сервис распознавания не смог обработать фотографию.", 502)
    except (URLError, TimeoutError, OSError):
        raise Problem("Сервис распознавания временно недоступен. Повторите запрос.", 502)

    if len(raw) > MAX_RESPONSE:
        raise Problem("Ответ сервиса распознавания слишком большой.", 502)
    try:
        reply = json.loads(raw)
    except (ValueError, UnicodeError):
        raise Problem("Сервис распознавания вернул некорректный JSON.", 502)
    return parse_answer(reply)


def complete_json(system_prompt: str, user_prompt: str) -> dict:
    """Выполняет текстовый запрос к тому же OpenAI-совместимому провайдеру."""
    url, key, model, timeout = _settings()
    payload = {
        "model": model,
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE + 1)
    except HTTPError as error:
        if error.code == 429:
            raise Problem("Превышен лимит запросов к ИИ. Попробуйте позже.", 429)
        if error.code in (401, 403):
            raise Problem("ИИ-сервис отклонил ключ доступа. Проверьте PHOTO_API_KEY.", 502)
        raise Problem("ИИ-сервис не смог сформировать меню.", 502)
    except (URLError, TimeoutError, OSError):
        raise Problem("ИИ-сервис временно недоступен. Повторите запрос.", 502)
    if len(raw) > MAX_RESPONSE:
        raise Problem("Ответ ИИ-сервиса слишком большой.", 502)
    try:
        reply = json.loads(raw)
    except (ValueError, UnicodeError):
        raise Problem("ИИ-сервис вернул некорректный ответ.", 502)
    return parse_answer(reply)
