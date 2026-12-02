
import base64
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from studio.services.common import Problem


def recognize_image(image: bytes) -> dict:
    """
    Отправляет изображение во внешний Vision API.

    Сервис должен принимать JSON с изображением в Base64
    и возвращать JSON с результатом распознавания.
    """

    api_url = os.getenv("PHOTO_API_URL", "").strip()
    api_key = os.getenv("PHOTO_API_KEY", "").strip()
    model = os.getenv("PHOTO_MODEL", "").strip()

    if not api_url.startswith("https://"):
        raise Problem("Не настроен защищённый адрес Vision API.", 503)

    if not model:
        raise Problem("Не указана модель распознавания PHOTO_MODEL.", 503)

    encoded_image = base64.b64encode(image).decode("ascii")

    payload = {
        "model": model,
        "image": encoded_image,
        "prompt": (
            "Распознай еду на фотографии. Определи название блюда, "
            "ингредиенты, примерный вес и пищевую ценность. "
            "Верни только JSON с полями dishName, isFood, estimated, "
            "warnings, totalWeightG, calories, proteinG, fatG, "
            "carbsG, ingredients. Все значения КБЖУ должны относиться "
            "к указанному весу. Оценки приблизительные."
        ),
    }

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    request = Request(
        api_url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urlopen(request, timeout=60) as response:
            raw = response.read(512001)

        if len(raw) > 512000:
            raise Problem("Ответ Vision API слишком большой.", 502)

        result = json.loads(raw)

        if not isinstance(result, dict):
            raise Problem("Vision API вернул некорректный ответ.", 502)

        return result

    except HTTPError as error:
        if error.code == 429:
            raise Problem("Превышен лимит запросов Vision API.", 429)
        raise Problem("Vision API не смог обработать фотографию.", 502)

    except (URLError, TimeoutError, OSError):
        raise Problem("Vision API временно недоступен.", 502)

    except (ValueError, UnicodeError):
        raise Problem("Vision API вернул некорректный JSON.", 502)
