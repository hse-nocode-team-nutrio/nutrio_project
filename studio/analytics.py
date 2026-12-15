from collections import Counter, defaultdict
from datetime import timedelta

from django.db.models import Avg, Q
from django.utils import timezone

from studio.models import Activity, MenuGeneration, Profile
from studio.services.common import Problem, body, choice, endpoint, event, iso_day

FEATURE_EVENTS = {
    "diary": {"food_log_saved"},
    "recipes": {"recipe_created"},
    "photo": {"photo_analysis_started"},
    "chat": {"agent_message_sent"},
    "menu": {"menu_generation_completed"},
}
MAX_PERIOD_DAYS = 366


def ratio(top, bottom):
    return round(100 * top / bottom, 1) if bottom else None


def report(start, end, is_test):
    """Calculate live product metrics exclusively from stored user activity."""
    excluded_admins = Q(user__is_staff=True) | Q(user__is_superuser=True)
    rows = list(
        Activity.objects.filter(is_test=is_test, at__date__range=(start, end))
        .exclude(excluded_admins)
        .order_by("at", "pk")
        .values_list("user_id", "kind", "at")
    )
    counts = Counter(kind for _, kind, _ in rows)
    menu_rows = MenuGeneration.objects.filter(
        is_test=is_test, created__date__range=(start, end), status=MenuGeneration.Status.COMPLETED
    ).exclude(Q(user__is_staff=True) | Q(user__is_superuser=True))
    menu_generated = menu_rows.count()
    menu_accepted = menu_rows.filter(accepted=True).count()
    menu_rejected = menu_rows.filter(accepted=False).count()
    menu_compliant = menu_rows.filter(within_target=True).count()
    rated_menus = menu_rows.exclude(rating__isnull=True)
    menu_rated = rated_menus.count()
    menu_rating = rated_menus.aggregate(value=Avg("rating"))["value"]
    states = {}
    registration_days = {}
    activity_days = defaultdict(set)
    feature_users = {feature: set() for feature in FEATURE_EVENTS}
    daily = {
        start + timedelta(days=offset): {"users": set(), "registrations": 0, "logs": 0}
        for offset in range((end - start).days + 1)
    }

    for uid, kind, at in rows:
        local_day = timezone.localdate(at)
        activity_days[uid].add(local_day)
        daily[local_day]["users"].add(uid)
        if kind == "registration_completed":
            registration_days.setdefault(uid, local_day)
            daily[local_day]["registrations"] += 1
            states.setdefault(uid, (1, None))
        if kind == "food_log_saved":
            daily[local_day]["logs"] += 1
        for feature, kinds in FEATURE_EVENTS.items():
            if kind in kinds:
                feature_users[feature].add(uid)

        if uid not in states:
            continue
        stage, first_log_day = states[uid]
        if stage == 1 and kind == "onboarding_completed":
            states[uid] = (2, None)
        elif stage == 2 and kind == "food_log_saved":
            states[uid] = (3, local_day)
        elif (
            stage == 3
            and kind == "diary_reopened"
            and first_log_day is not None
            and local_day > first_log_day
        ):
            states[uid] = (4, first_log_day)

    levels = [sum(state[0] >= level for state in states.values()) for level in range(1, 5)]
    active_users = len(activity_days)
    logging_users = len(feature_users["diary"])
    adoption = {
        feature: {
            "users": len(users),
            "rate": ratio(len(users), active_users),
        }
        for feature, users in feature_users.items()
    }
    retention = {}
    for offset in (1, 7):
        eligible = 0
        returned = 0
        for uid, registration_day in registration_days.items():
            target_day = registration_day + timedelta(days=offset)
            if target_day > end:
                continue
            eligible += 1
            returned += target_day in activity_days[uid]
        retention[f"d{offset}Eligible"] = eligible
        retention[f"d{offset}Returned"] = returned
        retention[f"d{offset}Retention"] = ratio(returned, eligible)

    return {
        "users": Profile.objects.filter(is_test=is_test, user__date_joined__date__lte=end)
        .exclude(excluded_admins)
        .count(),
        "registered": levels[0],
        "onboarded": levels[1],
        "firstLog": levels[2],
        "returned": levels[3],
        "registrationConversion": ratio(levels[1], levels[0]),
        "logConversion": ratio(levels[2], levels[1]),
        "returnConversion": ratio(levels[3], levels[2]),
        "activeUsers": active_users,
        "averageDau": round(sum(len(day["users"]) for day in daily.values()) / len(daily), 1),
        "totalEvents": len(rows),
        "recipeAuthors": len(feature_users["recipes"]),
        "recipes": counts["recipe_created"],
        "logs": counts["food_log_saved"],
        "loggingUsers": logging_users,
        "logsPerUser": round(counts["food_log_saved"] / logging_users, 1) if logging_users else None,
        "photos": counts["photo_analysis_started"],
        "photoUsers": len(feature_users["photo"]),
        "photoCompleted": counts["photo_analysis_completed"],
        "photoErrors": counts["photo_analysis_failed"],
        "photoSuccessRate": ratio(counts["photo_analysis_completed"], counts["photo_analysis_started"]),
        "photoErrorRate": ratio(counts["photo_analysis_failed"], counts["photo_analysis_started"]),
        "chats": counts["agent_message_sent"],
        "chatUsers": len(feature_users["chat"]),
        "chatResponses": counts["agent_response_received"],
        "chatResponseRate": ratio(counts["agent_response_received"], counts["agent_message_sent"]),
        "menuGenerated": menu_generated,
        "menuAccepted": menu_accepted,
        "menuRejected": menu_rejected,
        "menuAcceptanceRate": ratio(menu_accepted, menu_generated),
        "menuCompliant": menu_compliant,
        "menuComplianceRate": ratio(menu_compliant, menu_generated),
        "menuRated": menu_rated,
        "menuAverageRating": round(menu_rating, 2) if menu_rating is not None else None,
        "popupShown": counts["agent_popup_shown"],
        "popupClicks": counts["agent_popup_clicked"],
        "popupRate": ratio(counts["agent_popup_clicked"], counts["agent_popup_shown"]),
        "disabled": counts["agent_disabled"],
        "saveFailures": counts["save_failed"],
        "adoption": adoption,
        **retention,
        "daily": [
            {
                "day": day.isoformat(),
                "activeUsers": len(values["users"]),
                "registrations": values["registrations"],
                "logs": values["logs"],
            }
            for day, values in daily.items()
        ],
        "events": dict(sorted(counts.items())),
    }


@endpoint("GET", onboarding=True)
def analytics(req):
    if not req.user.is_superuser:
        raise Problem("Требуются права суперпользователя.", 403)
    end = iso_day(req.GET["end"]) if req.GET.get("end") else timezone.localdate()
    start = iso_day(req.GET["start"]) if req.GET.get("start") else end - timedelta(days=29)
    if start > end:
        raise Problem("Проверьте порядок дат.")
    if (end - start).days + 1 > MAX_PERIOD_DAYS:
        raise Problem(f"Выберите период не более {MAX_PERIOD_DAYS} дней.")
    is_test = req.GET.get("test") == "1"
    days = (end - start).days + 1
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=days - 1)
    return {
        "metrics": report(start, end, is_test),
        "previous": report(previous_start, previous_end, is_test),
        "start": start,
        "end": end,
        "comparison": {"start": previous_start, "end": previous_end},
        "isTest": is_test,
        "generatedAt": timezone.now().isoformat(),
    }


@endpoint("POST")
def interaction(req):
    kind = choice(body(req).get("kind"), ("ingredient_added", "food_log_started", "save_failed"))
    event(req.user, kind)
    return {"ok": True}
