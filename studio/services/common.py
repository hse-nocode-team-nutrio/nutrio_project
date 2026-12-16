import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import wraps
from uuid import UUID

from django.core.exceptions import RequestDataTooBig
from django.db import OperationalError, transaction
from django.http import Http404, HttpResponseBase, JsonResponse

from studio.models import Activity, Profile, Receipt


class Problem(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status


def number(value, low, high, label, *, integer=False):
    try:
        n = Decimal(str(value))
        if not n.is_finite() or n < Decimal(str(low)) or n > Decimal(str(high)) or (integer and n != int(n)):
            raise ValueError
        return int(n) if integer else float(n)
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        raise Problem(f"{label} — введите {'целое ' if integer else ''}число от {low} до {high}.")


def title(value, label="Название", limit=120):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise Problem(f"{label} — заполните поле (до {limit} символов).")
    return value.strip()


def iso_day(value):
    try:
        d = date.fromisoformat(value)
        if d.year < 1900 or d.year > 2200:
            raise ValueError
        return d
    except (ValueError, TypeError):
        raise Problem("Выберите корректную дату.")


def choice(value, values):
    if not isinstance(value, (str, int)) or value not in values:
        raise Problem("Выберите значение из списка.")
    return value


def profile(user):
    return Profile.objects.get_or_create(user=user)[0]


def event(user, kind):
    Activity.objects.create(user=user, kind=kind, is_test=profile(user).is_test)


def body(req):
    try:
        obj = json.loads(req.body)
        if not isinstance(obj, dict):
            raise ValueError
        return obj
    except (ValueError, UnicodeError):
        raise Problem("Не удалось прочитать данные формы.")


def once(req, data, operation):
    try:
        key = UUID(str(data.get("requestId")))
    except ValueError:
        raise Problem("Не найден идентификатор операции. Откройте форму ещё раз.")
    stamp = hashlib.sha256(
        (req.path + json.dumps(data, sort_keys=True, ensure_ascii=False)).encode()
    ).hexdigest()
    with transaction.atomic():
        old = Receipt.objects.filter(user=req.user, key=key).first()
        if old:
            if old.stamp != stamp:
                raise Problem("Эта версия формы уже сохранена.", 409)
            return old.result
        result = operation()
        Receipt.objects.create(user=req.user, key=key, stamp=stamp, result=result)
        return result


def endpoint(*methods, public=False, onboarding=False):
    def wrap(func):
        @wraps(func)
        def run(req, *args, **kwargs):
            try:
                if req.method not in methods:
                    raise Problem("Метод не поддерживается.", 405)
                if not public and not req.user.is_authenticated:
                    raise Problem("Сессия завершилась. Войдите снова.", 401)
                if not public and not onboarding and not profile(req.user).complete:
                    raise Problem("Завершите персональную анкету.", 403)
                result = func(req, *args, **kwargs)
                if isinstance(result, HttpResponseBase):
                    return result
                return JsonResponse(result, json_dumps_params={"ensure_ascii": False})
            except Problem as exc:
                return JsonResponse({"error": exc.message}, status=exc.status)
            except Http404:
                return JsonResponse({"error": "Запись не найдена."}, status=404)
            except RequestDataTooBig:
                return JsonResponse({"error": "Файл слишком большой."}, status=413)
            except OperationalError:
                return JsonResponse({"error": "База временно недоступна. Повторите сохранение."}, status=503)

        return run

    return wrap
