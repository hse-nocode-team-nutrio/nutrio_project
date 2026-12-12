"""Проверяет OpenRouter, не выводя ключ и содержимое ответа."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv


def main():
    load_dotenv()
    key = os.getenv("AI_API_KEY", "").strip()
    model = os.getenv("AI_MODEL", "").strip()
    if not key:
        print("KEY_MISSING: ключ не найден в .env")
        return 1
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Ответь одним словом: готово."}],
        "max_tokens": 16,
    }
    if model == "nvidia/nemotron-3.5-super-vl:free":
        payload["reasoning"] = {"enabled": False}
    request = Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Title": "Nutrio local validation",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.loads(response.read())
        if result.get("choices"):
            print("OK: ключ принят, модель ответила")
            return 0
        print("UNEXPECTED_RESPONSE: сервис ответил без choices")
        return 1
    except HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace").replace(key, "<hidden>")
        try:
            error = json.loads(raw).get("error", {})
            message = error.get("message", "") if isinstance(error, dict) else str(error)
        except ValueError:
            message = raw
        print(f"HTTP_{exc.code}: {message or raw[:1000] or 'запрос отклонён'}")
        return 1
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        print(f"NETWORK_ERROR: {type(exc).__name__}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
