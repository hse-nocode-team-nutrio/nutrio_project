import json
import logging
import os
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

from studio.accounts import DEFAULT_PREFS, throttle
from studio.kitchen import valid_id
from studio.menu_jobs import MenuQueueFull, enqueue_menu, fail_if_stale
from studio.models import Conversation, Log, MenuGeneration, Message, Notice
from studio.services import agent, micros, photo
from studio.services.menu_balance import day_totals
from studio.services.menu_generation import (
    generation_payload,
    menu_defaults,
    save_menu_recipes,
    validate_input,
)
from studio.services.common import Problem, body, choice, endpoint, event, iso_day, number, profile, title

logger = logging.getLogger(__name__)

NEUTRAL = {
    "welcome": "Добро пожаловать! Можно начать с одного блюда, которое вы сегодня ели.",
    "empty": "Хотите записать сегодняшний обед? Можно начать с одного ингредиента.",
    "return": "Загляните в дневник за неделю, чтобы вспомнить блюда, которые вам понравились.",
    "saved": "Ваши блюда под рукой. В следующий раз сохранённую порцию можно добавить за пару шагов.",
}


def _photo_throttle(user_id):
    if os.getenv("PHOTO_UNLIMITED", "").strip() != "1":
        throttle(f"photo:{user_id}", 10, 3600)


@endpoint("POST")
def analyze(req):
    raw = photo.clean_photo(req.FILES.get("image"))
    _photo_throttle(req.user.pk)
    event(req.user, "photo_analysis_started")
    try:
        result = photo.recognize(raw)
    except Problem:
        event(req.user, "photo_analysis_failed")
        raise
    event(req.user, "photo_analysis_completed")
    return result


@endpoint("POST", onboarding=True)
def label(req):
    from studio.services.vision import recognize_image

    _photo_throttle(req.user.pk)
    image = photo.clean_photo(req.FILES.get("image"))
    result = recognize_image(image, system_prompt=(
        "Прочитай этикетку продукта. Верни JSON с полями name, kcal, protein, fat, carbs. "
        "Бери только явно напечатанные значения на 100 г: ккал и граммы БЖУ. "
        "Не используй показатели на порцию или 100 мл. Не угадывай: для отсутствующих "
        "или неразборчивых полей верни null. В дополнительном объекте micros указывай "
        "только явно приведённые на 100 г показатели, совпадающие по единице и форме, "
        "для RAE, DFE и NE эквивалент должен быть указан явно. Не вычисляй их из процентов. "
        + json.dumps({k: (v[0], v[1]) for k, v in micros.DEFINITIONS.items()}, ensure_ascii=False)
    ), user_prompt="Прочитай название и таблицу пищевой ценности.")
    values = {}
    for key in ("kcal", "protein", "fat", "carbs"):
        v = result.get(key)
        if type(v) in (float, int) and 0 <= v <= (1000 if key == "kcal" else 100):
            values[key] = round(v, 2)
    raw = result.get("micros")
    if isinstance(raw, dict):
        parsed = {}
        for key in micros.DEFINITIONS:
            value = raw.get(key)
            if type(value) not in (int, float):
                continue
            try:
                parsed.update(micros.clean({key: value}))
            except Problem:
                continue
        if parsed:
            values["micros"] = parsed
    if not values:
        raise Problem("Значения на 100 г не читаются. Введите их вручную.", 422)
    if isinstance(result.get("name"), str):
        values["name"] = result["name"].strip()[:120]
    return values


@endpoint("GET", "POST")
def chat(req):
    convs = Conversation.objects.filter(user=req.user)
    if req.method == "GET":
        conv = (
            get_object_or_404(convs, pk=valid_id(req.GET["id"]))
            if req.GET.get("id")
            else convs.order_by("-pk").first()
        )
        return {
            "conversations": list(convs.order_by("-pk").values("id", "title")),
            "id": conv.pk if conv else None,
            "messages": list(conv.messages.order_by("pk").values("role", "body", "sources")) if conv else [],
        }
    d = body(req)
    if d.get("action") == "clear":
        convs.delete()
        return {"ok": True}
    question = title(d.get("message"), "Сообщение", 2400)
    conv = get_object_or_404(convs, pk=valid_id(d["id"])) if d.get("id") else None
    throttle(f"chat:{req.user.pk}", 15, 3600)
    # A retry of an unavailable provider leaves the question in the form.
    event(req.user, "agent_message_sent")
    history = (
        [{"role": m.role, "content": m.body} for m in reversed(list(conv.messages.order_by("-pk")[:8]))]
        if conv
        else []
    )
    day = iso_day(d["date"]) if d.get("date") else timezone.localdate()
    text, sources = agent.answer(req.user, question, history, day=day)
    with transaction.atomic():
        conv = conv or convs.create(user=req.user, title=question[:75])
        Message.objects.create(conversation=conv, role="user", body=question)
        Message.objects.create(conversation=conv, role="assistant", body=text, sources=sources)
        event(req.user, "agent_response_received")
    return {"id": conv.pk, "message": text, "sources": sources}


@endpoint("POST")
def notice(req):
    d = body(req)
    prefs = {**DEFAULT_PREFS, **profile(req.user).preferences}
    qs = Notice.objects.filter(user=req.user)
    if d.get("action") in ("dismiss", "later", "reply"):
        with transaction.atomic():
            n = get_object_or_404(qs.select_for_update(), pk=valid_id(d.get("id")))
            if not n.action:
                n.action = d["action"]
                n.save()
                event(req.user, "agent_popup_clicked" if n.action == "reply" else "agent_popup_dismissed")
        req.session["nutri_closed"] = True
        return {"ok": True}
    if not prefs["enabled"] or not prefs["motivation"] or req.session.get("nutri_closed"):
        return {"notice": None}
    surface = choice(d.get("surface"), ("dashboard", "diary", "foods"))
    overrides = {}
    path = settings.BASE_DIR / "prompts" / "agent_triggers.md"
    if path.is_file():
        try:
            overrides = json.loads(path.read_text(encoding="utf-8").split("```json")[1].split("```")[0])
            if not isinstance(overrides, dict):
                overrides = {}
        except (IndexError, ValueError):
            overrides = {}
    with transaction.atomic():
        today = timezone.localdate()
        last = qs.order_by("-at").first()
        gap = max(2, int(os.getenv("NUTRI_NOTICE_HOURS", "4")))
        if (last and last.at > timezone.now() - timedelta(hours=gap)) or qs.filter(
            at__date=today
        ).count() >= prefs["frequency"]:
            return {"notice": None}
        code = "welcome" if not last else "return"
        if surface == "diary" and not Log.objects.filter(user=req.user, day=today).exists():
            code = "empty"
        if surface == "foods":
            code = "saved"
        if last and last.code == code:
            code = "welcome" if code == "return" else "return"
        message = overrides.get(code, NEUTRAL[code])
        if not isinstance(message, str) or not 1 <= len(message) <= 240:
            message = NEUTRAL[code]
        n = qs.create(user=req.user, code=code)
        event(req.user, "agent_popup_shown")
    if os.getenv("NUTRI_AI_NOTICES") == "1":
        try:
            message, _ = agent.answer(req.user, message, [], proactive=True)
        except Problem:
            pass
    return {"notice": {"id": n.pk, "text": message}}


@endpoint("GET")
def menu_config(req):
    return menu_defaults(req.user)


def _menu_job_response(generation):
    status = 202 if generation.status == MenuGeneration.Status.PENDING else 200
    return JsonResponse(
        generation_payload(generation),
        status=status,
        json_dumps_params={"ensure_ascii": False},
    )


@endpoint("POST")
def menu_generate(req):
    d = body(req)
    try:
        request_id = UUID(str(d.get("requestId")))
    except (ValueError, TypeError, AttributeError):
        raise Problem("Обновите форму генератора и повторите запрос.")

    existing = MenuGeneration.objects.filter(
        user=req.user,
        request_id=request_id,
    ).first()
    if existing:
        return _menu_job_response(fail_if_stale(existing))

    # Ошибки формы возвращаем сразу, не создавая фоновое задание.
    payload = validate_input(req.user, d)
    throttle(f"menu:{req.user.pk}", 5, 3600)
    generation, created = MenuGeneration.objects.get_or_create(
        user=req.user,
        request_id=request_id,
        defaults={
            "status": MenuGeneration.Status.PENDING,
            "request_payload": payload,
            "is_test": profile(req.user).is_test,
        },
    )
    if not created:
        return _menu_job_response(fail_if_stale(generation))

    event(req.user, "menu_generation_started")
    try:
        enqueue_menu(generation.pk)
    except MenuQueueFull:
        generation.status = MenuGeneration.Status.FAILED
        generation.error = "Очередь генерации заполнена. Повторите запрос через несколько минут."
        generation.completed = timezone.now()
        generation.save(update_fields=["status", "error", "completed", "updated"])
        event(req.user, "menu_generation_failed")
        raise Problem(generation.error, 503)
    except Exception:
        generation.status = MenuGeneration.Status.FAILED
        generation.error = "Не удалось запустить генерацию. Повторите запрос."
        generation.completed = timezone.now()
        generation.save(update_fields=["status", "error", "completed", "updated"])
        event(req.user, "menu_generation_failed")
        logger.exception("Could not enqueue menu generation: id=%s", generation.pk)
        raise Problem(generation.error, 503)

    return _menu_job_response(generation)


@endpoint("GET")
def menu_status(req, generation_id):
    generation = get_object_or_404(
        MenuGeneration,
        user=req.user,
        pk=valid_id(generation_id),
    )
    return generation_payload(fail_if_stale(generation))


@endpoint("POST")
def menu_feedback(req, generation_id):
    d = body(req)
    with transaction.atomic():
        generation = get_object_or_404(
            MenuGeneration.objects.select_for_update(), user=req.user, pk=valid_id(generation_id),
            status=MenuGeneration.Status.COMPLETED,
        )
        action = d.get("action")
        if action == "snacks":
            options = generation.menu.get("snackOptions", [])
            if generation.accepted is not None or not options:
                raise Problem("Перекусы в этом меню уже нельзя изменить.", 409)
            generation.menu["snackIndex"] = number(d.get("index"), -1, len(options) - 1, "Вариант", integer=True)
            generation.totals, generation.within_target = day_totals(generation.menu, generation.targets)
            generation.save(update_fields=["menu", "totals", "within_target", "updated"])
        elif action in ("accept", "reject"):
            if generation.accepted is not None:
                raise Problem("Решение по этому меню уже сохранено.", 409)
            if action == "accept":
                save_menu_recipes(generation)
            generation.accepted = action == "accept"
            generation.decided = timezone.now()
            generation.save(update_fields=["accepted", "decided"])
            event(req.user, "menu_accepted" if generation.accepted else "menu_rejected")
        elif action == "rate":
            if generation.accepted is not True:
                raise Problem("Оценить можно только принятое меню.")
            if generation.rating is not None:
                raise Problem("Вы уже оценили это меню.", 409)
            generation.rating = number(d.get("rating"), 1, 5, "Оценка", integer=True)
            comment = d.get("comment", "")
            if not isinstance(comment, str) or len(comment) > 500:
                raise Problem("Комментарий должен содержать не более 500 символов.")
            generation.comment = comment.strip()
            generation.rated = timezone.now()
            generation.save(update_fields=["rating", "comment", "rated"])
            event(req.user, "menu_rated")
        else:
            raise Problem("Неизвестное действие.")
    return generation_payload(generation)
