import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from studio.services.common import Problem


def send(prefix, content, mime):
    url = os.getenv(prefix + "_URL", "")
    if not url.startswith("https://"):
        raise Problem("Внешний сервис не настроен.", 503)
    headers = {"Content-Type": mime, "Accept": "application/json"}
    if prefix == "AI_API":
        headers["X-Title"] = "Nutrio"
    if key := os.getenv(prefix + "_KEY"):
        headers["Authorization"] = "Bearer " + key
    try:
        with urlopen(Request(url, data=content, headers=headers), timeout=60 if prefix == "AI_API" else 20) as response:
            raw = response.read(512001)
            if len(raw) > 512000:
                raise ValueError
            return json.loads(raw)
    except HTTPError as exc:
        if exc.code == 429:
            raise Problem("Достигнут лимит сервиса. Попробуйте позже.", 429)
        if exc.code == 401:
            raise Problem("Сервис отклонил API-ключ. Проверьте настройки внешнего сервиса.", 503)
        if exc.code == 403:
            raise Problem("Внешний сервис запретил запрос. Проверьте права ключа, лимиты и настройки доступа.", 503)
        raise Problem("Поставщик не смог обработать запрос.", 502)
    except (URLError, TimeoutError, ValueError, OSError):
        raise Problem("Сервис временно недоступен. Повторите запрос.", 502)
