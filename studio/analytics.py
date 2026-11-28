from collections import Counter
from datetime import date, timedelta

from django.utils import timezone

from studio.models import Activity, Profile
from studio.services.common import Problem, body, choice, endpoint, event, iso_day


def ratio(top, bottom):
    return round(100 * top / bottom, 1) if bottom else None


def report(start, end, is_test):
    base = Activity.objects.filter(is_test=is_test, at__date__range=(start, end))
    counts = Counter(base.values_list("kind", flat=True))
    states: dict[int, tuple[int, date | None]] = {}
    for uid, kind, at in base.order_by("at", "pk").values_list("user_id", "kind", "at"):
        if kind == "registration_completed":
            states.setdefault(uid, (1, None))
        if uid not in states:
            continue
        stage, day = states[uid]
        local_day = timezone.localdate(at)
        if stage == 1 and kind == "onboarding_completed":
            states[uid] = (2, None)
        elif stage == 2 and kind == "food_log_saved":
            states[uid] = (3, local_day)
        elif stage == 3 and kind == "diary_reopened" and day is not None and local_day > day:
            states[uid] = (4, day)
    levels = [sum(state[0] >= i for state in states.values()) for i in range(1, 5)]
    return {
        "users": Profile.objects.filter(is_test=is_test, user__date_joined__date__lte=end).count(),
        "registered": levels[0],
        "onboarded": levels[1],
        "firstLog": levels[2],
        "returned": levels[3],
        "registrationConversion": ratio(levels[1], levels[0]),
        "logConversion": ratio(levels[2], levels[1]),
        "returnConversion": ratio(levels[3], levels[2]),
        "recipeAuthors": base.filter(kind="recipe_created").values("user_id").distinct().count(),
        "recipes": counts["recipe_created"],
        "logs": counts["food_log_saved"],
        "photos": counts["photo_analysis_started"],
        "photoErrorRate": ratio(counts["photo_analysis_failed"], counts["photo_analysis_started"]),
        "chats": counts["agent_message_sent"],
        "popupClicks": counts["agent_popup_clicked"],
        "popupRate": ratio(counts["agent_popup_clicked"], counts["agent_popup_shown"]),
        "disabled": counts["agent_disabled"],
        "events": dict(sorted(counts.items())),
    }


@endpoint("GET", onboarding=True)
def analytics(req):
    if not req.user.is_staff:
        raise Problem("Требуются права администратора.", 403)
    end = iso_day(req.GET["end"]) if req.GET.get("end") else timezone.localdate()
    start = iso_day(req.GET["start"]) if req.GET.get("start") else end - timedelta(days=29)
    if start > end:
        raise Problem("Проверьте порядок дат.")
    return {"metrics": report(start, end, req.GET.get("test") == "1"), "start": start, "end": end}


@endpoint("POST")
def interaction(req):
    kind = choice(body(req).get("kind"), ("ingredient_added", "food_log_started", "save_failed"))
    event(req.user, kind)
    return {"ok": True}
