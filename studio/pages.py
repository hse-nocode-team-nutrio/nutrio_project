from django.conf import settings
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from studio.services.micros import DEFINITIONS
from studio.meals import meal_options
from studio.models import Activity
from studio.services.common import event, profile

PUBLIC = {"home", "login", "register", "forgot", "reset"}
TITLES = {
    "home": "Питание в вашем ритме",
    "login": "Вход",
    "register": "Регистрация",
    "forgot": "Восстановление пароля",
    "reset": "Новый пароль",
    "onboarding": "Персональная анкета",
    "dashboard": "Обзор дня",
    "diary": "Дневник питания",
    "calculator": "Калькулятор КБЖУ",
    "foods": "Продукты и блюда",
    "photo-analysis": "Фотоанализ",
    "menu": "Генерация меню",
    "assistant": "Мой нутрициолог",
    "profile": "Личный профиль",
    "settings": "Настройки",
    "analytics": "Продуктовая аналитика",
}


@require_GET
@ensure_csrf_cookie
def screen(req, page="home", **kwargs):
    logged = req.user.is_authenticated
    complete = logged and profile(req.user).complete
    if page == "analytics":
        if not logged or not req.user.is_superuser:
            return HttpResponseForbidden("Для просмотра аналитики необходим аккаунт суперпользователя.")
    elif page not in PUBLIC and not logged:
        return redirect("/login")
    elif logged and page in ("home", "register", "login"):
        return redirect("/dashboard" if complete else "/onboarding")
    elif logged and page not in PUBLIC and not complete and page != "onboarding":
        return redirect("/onboarding")
    elif page == "onboarding" and complete:
        return redirect("/dashboard")
    if page == "diary" and req.session.get("diary_seen") != str(timezone.localdate()):
        if Activity.objects.filter(
            user=req.user, kind="food_log_saved", at__date__lt=timezone.localdate()
        ).exists():
            event(req.user, "diary_reopened")
        req.session["diary_seen"] = str(timezone.localdate())
    return render(
        req,
        "studio/screen.html",
        {
            "page": page,
            "micro_definitions": DEFINITIONS,
            "preview_mode": settings.ROOT_URLCONF == "config.preview_urls",
            "title": TITLES[page],
            "public": page in PUBLIC,
            "workspace": page not in PUBLIC | {"onboarding"},
            "meal_options": meal_options(profile(req.user).answers) if logged else {},
            "today": timezone.localdate().isoformat(),
        },
    )
