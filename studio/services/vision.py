"""Распознавание еды по фото через внешний Vision-сервис.

Для PHOTO_PROVIDER=yandex используется отдельный модуль yandex_vision.
По умолчанию используется OpenAI-совместимый формат «chat completions»: его понимают
OpenRouter, Yandex AI Studio и многие другие сервисы. Поэтому сервис
меняется только переменными окружения, без правки кода:

    PHOTO_API_URL  — адрес, например https://openrouter.ai/api/v1/chat/completions
    PHOTO_API_KEY  — ключ доступа, обязателен (передаётся как «Authorization: Bearer ...»)
    PHOTO_MODEL    — модель, которая умеет работать с изображениями
    PHOTO_FALLBACK_MODELS — до четырёх резервных :free моделей OpenRouter через запятую
    PHOTO_TIMEOUT  — необязательно, сколько секунд ждать ответа (по умолчанию 60)

Подробная инструкция: docs/photo-recognition.md
"""

import base64
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from http.client import HTTPException
from threading import BoundedSemaphore
import json
import logging
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from studio.services.common import Problem

NOT_CONFIGURED = "ИИ-сервис пока не подключён. Проверьте PHOTO_API_URL, PHOTO_API_KEY и PHOTO_MODEL."
MENU_NOT_CONFIGURED = "Генератор меню пока не подключён. Проверьте MENU_API_URL, MENU_API_KEY и MENU_MODEL или общие PHOTO_* настройки."
MAX_RESPONSE = 512_000
logger = logging.getLogger(__name__)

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


def _menu_settings():
    """Настройки текстовой модели; при их отсутствии используются PHOTO_*."""
    url = (os.getenv("MENU_API_URL") or os.getenv("PHOTO_API_URL") or "").strip()
    key = (os.getenv("MENU_API_KEY") or os.getenv("PHOTO_API_KEY") or "").strip()
    model = (os.getenv("MENU_MODEL") or os.getenv("PHOTO_MODEL") or "").strip()
    if not url or not key or not model:
        raise Problem(MENU_NOT_CONFIGURED, 503)
    if not url.startswith("https://"):
        raise Problem("Адрес ИИ-сервиса для меню должен начинаться с https://.", 503)
    try:
        timeout = float(os.getenv("MENU_TIMEOUT", "") or 35)
    except ValueError:
        timeout = 35.0
    if not 1 <= timeout <= 300:
        timeout = 35.0
    try:
        max_tokens = int(os.getenv("MENU_MAX_TOKENS", "") or 2200)
    except ValueError:
        max_tokens = 2200
    if not 256 <= max_tokens <= 8000:
        max_tokens = 2200
    return url, key, model, timeout, max_tokens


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


# OpenRouter can try up to three free models per request. A second, disjoint
# group also covers stalled responses and content that fails local validation.
_ROUTE_DELAY = 14.0
_ROUTE_DEADLINE = 48.0
_ROUTE_BUSY = "Распознавание временно занято. Попробуйте позже или введите данные вручную."
_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="photo")
_slots = BoundedSemaphore(6)


class _StopRouting(Problem):
    """Retrying with a different model cannot fix account or input errors."""


def _submit(fn, *args):
    if not _slots.acquire(blocking=False):
        return None
    try:
        job = _pool.submit(fn, *args)
    except Exception:
        _slots.release()
        raise
    job.add_done_callback(lambda _: _slots.release())
    return job


def _routed_image(models, timeout, send):
    # A socket timeout alone doesn't bound a response with intermittent data.
    deadline = time.monotonic() + min(_ROUTE_DEADLINE, timeout)
    groups = [models[:3], models[3:]] if len(models) > 3 else [[models[0]], models[1:]]
    pending, failures = set(), []
    try:
        for i, group in enumerate(groups):
            left = deadline - time.monotonic()
            if left <= 0:
                break
            job = _submit(send, group, left)
            if job is not None:
                pending.add(job)
            until = deadline if i else min(deadline, time.monotonic() + min(_ROUTE_DELAY, left / 2))
            while pending:
                done, pending = wait(pending, max(0, until - time.monotonic()), return_when=FIRST_COMPLETED)
                if not done:
                    break
                for finished in done:
                    try:
                        return finished.result()
                    except _StopRouting:
                        raise
                    except Problem as exc:
                        failures.append(exc.status)
                        logger.warning("Photo route failed: status=%s", exc.status)
        logger.warning("Photo routes exhausted: statuses=%s pending=%s", failures, len(pending))
        if failures and not pending and all(status == 429 for status in failures):
            raise Problem("Бесплатные модели сейчас перегружены. Попробуйте позже или введите данные вручную.", 429)
        raise Problem(_ROUTE_BUSY, 503)
    finally:
        for job in pending:
            job.cancel()


def recognize_image(image: bytes, *, system_prompt=SYSTEM_PROMPT, user_prompt=USER_PROMPT, validate=None) -> dict:
    provider = os.getenv("PHOTO_PROVIDER", "default").strip().lower()
    if provider == "yandex":
        from studio.services import yandex_vision

        return yandex_vision.recognize(
            image, validate=validate, system_prompt=system_prompt, user_prompt=user_prompt
        )
    if provider not in ("", "default"):
        raise Problem("Неизвестный сервис распознавания.", 503)
    url, key, model, timeout = _settings()
    fallback = os.getenv("PHOTO_FALLBACK_MODELS", "").strip()
    if not fallback:
        result = _request_image(url, key, image, [model], timeout, system_prompt, user_prompt)
        return validate(result) if validate else result

    models = list(dict.fromkeys([model] + [v.strip() for v in fallback.split(",") if v.strip()]))
    if (url != "https://openrouter.ai/api/v1/chat/completions" or not 2 <= len(models) <= 5
            or not all(re.fullmatch(r"[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+:free", m) for m in models)):
        raise Problem("Проверьте настройки бесплатных моделей распознавания.", 503)

    def send(group, seconds):
        result = _request_image(url, key, image, group, seconds, system_prompt, user_prompt)
        if validate:
            return validate(result)
        if not any(k in result for k in ("kcal", "protein", "fat", "carbs", "micros")):
            raise Problem("Ответ не содержит полей этикетки.", 502)
        return result

    return _routed_image(models, timeout, send)


def _request_image(url, key, image, models, timeout, system_prompt, user_prompt):
    payload = build_payload(image, models[0], system_prompt, user_prompt)
    if len(models) > 1:
        del payload["model"]
        payload["models"] = models

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": f"Bearer {key}",
    }
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE + 1)
    except HTTPError as error:
        if error.code == 429:
            try:
                info = json.loads(error.read(4096)).get("error") or {}
                source = (info.get("metadata") or {}).get("provider_name")
                if not source and "day" in str(info.get("message", "")).lower():
                    raise _StopRouting("Дневной лимит распознавания исчерпан. Введите данные вручную.", 429)
            except (ValueError, AttributeError, OSError):
                pass
            raise Problem("Превышен лимит запросов к сервису распознавания. Попробуйте позже.", 429)
        if error.code in (401, 403):
            try:
                details = error.read(2000).decode("utf-8", "replace").lower()
            except Exception:
                details = ""
            if "region" in details or "location" in details or "country" in details:
                raise _StopRouting("Сервис распознавания недоступен из региона сервера.", 502)
            raise _StopRouting("Сервис распознавания отклонил ключ доступа. Проверьте PHOTO_API_KEY.", 502)
        if error.code in (400, 402, 413, 422):
            raise _StopRouting("Сервис отклонил запрос распознавания.", 502)
        raise Problem("Сервис распознавания не смог обработать фотографию.", 502)
    except (URLError, TimeoutError, OSError, HTTPException):
        raise Problem("Сервис распознавания временно недоступен. Повторите запрос.", 502)

    if len(raw) > MAX_RESPONSE:
        raise Problem("Ответ сервиса распознавания слишком большой.", 502)
    try:
        reply = json.loads(raw)
    except (ValueError, UnicodeError):
        logger.warning("Vision provider returned invalid JSON (%s bytes)", len(raw))
        raise Problem("Сервис распознавания вернул некорректный JSON.", 502)
    try:
        result = parse_answer(reply)
        if isinstance(reply, dict) and reply.get("model") in models:
            logger.info("Photo response from %s", reply["model"])
        return result
    except Problem:
        logger.warning("Vision provider returned unexpected format (%s bytes)", len(raw))
        raise


def complete_json(system_prompt: str, user_prompt: str) -> dict:
    """Выполняет ограниченный по времени и размеру текстовый запрос к ИИ."""
    url, key, model, timeout, max_tokens = _menu_settings()
    payload = {
        "model": model,
        "temperature": 0.3,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if model == "nvidia/nemotron-3.5-super-vl:free":
        payload["reasoning"] = {"enabled": False}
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
    started = time.monotonic()
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE + 1)
    except HTTPError as error:
        logger.warning(
            "Menu provider HTTP error: status=%s elapsed_ms=%s",
            error.code,
            round((time.monotonic() - started) * 1000),
        )
        if error.code in (402, 429):
            raise Problem("Превышен лимит запросов к ИИ. Попробуйте позже.", 429)
        if error.code in (401, 403):
            raise Problem("ИИ-сервис отклонил ключ доступа. Проверьте MENU_API_KEY или PHOTO_API_KEY.", 502)
        if error.code in (408, 425, 500, 502, 503, 504):
            raise Problem("ИИ-сервис временно перегружен. Повторите запрос через минуту.", 503)
        raise Problem("ИИ-сервис не смог сформировать меню.", 502)
    except (URLError, TimeoutError, OSError):
        logger.warning(
            "Menu provider unavailable: elapsed_ms=%s",
            round((time.monotonic() - started) * 1000),
        )
        raise Problem("ИИ отвечает дольше обычного. Повторите запрос через минуту.", 503)
    logger.info(
        "Menu provider response: model=%s elapsed_ms=%s prompt_chars=%s",
        model,
        round((time.monotonic() - started) * 1000),
        len(system_prompt) + len(user_prompt),
    )
    if len(raw) > MAX_RESPONSE:
        raise Problem("Ответ ИИ-сервиса слишком большой.", 502)
    try:
        reply = json.loads(raw)
    except (ValueError, UnicodeError):
        logger.warning("Menu provider returned invalid JSON (%s bytes)", len(raw))
        raise Problem("ИИ-сервис вернул некорректный ответ.", 502)
    # Some gateways report a provider error inside a successful HTTP response.
    error = reply.get("error") if isinstance(reply, dict) else None
    if isinstance(error, dict) and str(error.get("code")) in {
        "402", "429", "insufficient_quota", "rate_limit_exceeded", "RESOURCE_EXHAUSTED",
    }:
        raise Problem("Превышен лимит запросов к ИИ. Попробуйте позже.", 429)
    try:
        return parse_answer(reply)
    except Problem as exc:
        logger.warning("Menu provider returned unexpected format (%s bytes)", len(raw))
        raise Problem("ИИ вернул неполное меню. Попробуйте сформировать его ещё раз.", 502) from exc
