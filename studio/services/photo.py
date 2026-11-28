import io
import os
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from studio.services.common import Problem, number, title
from studio.services.providers import send

FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
FIELDS = ("calories", "proteinG", "fatG", "carbsG")


def clean_photo(upload):
    if not upload or upload.size > 8 * 1024 * 1024:
        raise Problem("Выберите JPEG, PNG или WebP размером до 8 МБ.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(upload) as img:
                if (
                    FORMATS.get(img.format or "") != upload.content_type
                    or img.width * img.height > 20_000_000
                ):
                    raise Problem("Проверьте формат изображения и разрешение до 20 Мп.")
                img.verify()
            upload.seek(0)
            with Image.open(upload) as img:
                frame = ImageOps.exif_transpose(img).convert("RGB")
                frame.thumbnail((1600, 1600))
                out = io.BytesIO()
                frame.save(out, format="JPEG", quality=85)
                return out.getvalue()
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise Problem("Изображение повреждено или слишком велико.")


def nullable(n):
    if n is None:
        return None
    if type(n) not in (int, float):
        raise ValueError
    return number(n, 0, 1000000, "Результат")


def validate_result(data):
    try:
        if (
            not isinstance(data, dict)
            or type(data["isFood"]) is not bool
            or type(data["estimated"]) is not bool
        ):
            raise ValueError
        if not isinstance(data["warnings"], list) or len(data["warnings"]) > 20:
            raise ValueError
        if not isinstance(data["ingredients"], list) or len(data["ingredients"]) > 150:
            raise ValueError
        result = {
            "dishName": title(data["dishName"]) if data["isFood"] else "",
            "isFood": data["isFood"],
            "warnings": [title(s, limit=400) for s in data["warnings"]],
            "estimated": data["estimated"],
            "ingredients": [],
            **{k: nullable(data[k]) for k in ("totalWeightG", *FIELDS)},
        }
        for row in data["ingredients"]:
            fid = row.get("foodId")
            if fid is not None and (type(fid) is not int or fid < 1):
                raise ValueError
            result["ingredients"].append(
                {
                    "name": title(row["name"]),
                    "foodId": fid,
                    **{k: nullable(row[k]) for k in ("weightG", *FIELDS)},
                }
            )
        return result
    except (KeyError, TypeError, ValueError, Problem):
        raise Problem("Поставщик вернул неполный или некорректный результат.", 502)


def recognize(image):
    if not os.getenv("PHOTO_API_URL"):
        raise Problem("Сервис распознавания пока не подключён. Вы можете добавить ингредиенты вручную.", 503)
    return validate_result(send("PHOTO_API", image, "image/jpeg"))
