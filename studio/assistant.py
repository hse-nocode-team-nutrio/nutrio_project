import json
import os
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from studio.accounts import DEFAULT_PREFS, throttle
from studio.kitchen import valid_id
from studio.models import Conversation, Log, MenuGeneration, Message, Notice
from studio.services import agent, photo
from studio.services.menu_generation import generate as generate_menu, generation_payload, menu_defaults
from studio.services.common import Problem, body, choice, endpoint, event, iso_day, number, profile, title


NEUTRAL = {
    "welcome": "Добро пожаловать! Можно начать с одного блюда, которое вы сегодня ели.",
    "empty": "Хотите записать сегодняшний обед? Можно начать с одного ингредиента.",
    "return": "Загляните в дневник за неделю, чтобы вспомнить блюда, которые вам понравились.",
    "saved": "Ваши блюда под рукой. В следующий раз сохранённую порцию можно добавить за пару шагов.",
}


@endpoint("POST")
def analyze(req):
    raw = photo.clean_photo(req.FILES.get("image"))
    throttle(f"photo:{req.user.pk}", 10, 3600)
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

    throttle(f"photo:{req.user.pk}", 10, 3600)
    image = photo.clean_photo(req.FILES.get("image"))
    result = recognize_image(image, system_prompt=(
        "Прочитай этикетку продукта. Верни JSON с полями name, kcal, protein, fat, carbs. "
        "Бери только явно напечатанные значения на 100 г: ккал и граммы БЖУ. "
        "Не используй показатели на порцию или 100 мл. Не угадывай: для отсутствующих "
        "или неразборчивых полей верни null."
    ), user_prompt="Прочитай название и таблицу пищевой ценности.")
    values = {}
    for key in ("kcal", "protein", "fat", "carbs"):
        v = result.get(key)
        if type(v) in (float, int) and 0 <= v <= (1000 if key == "kcal" else 100):
            values[key] = round(v, 2)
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


@endpoint("POST")
def menu_generate(req):
    d = body(req)
    try:
        request_id = UUID(str(d.get("requestId")))
    except (ValueError, TypeError, AttributeError):
        raise Problem("Обновите форму генератора и повторите запрос.")
    existing = MenuGeneration.objects.filter(user=req.user, request_id=request_id).first()
    if existing:
        if existing.status == MenuGeneration.Status.COMPLETED:
            return generation_payload(existing)
        raise Problem("Этот запрос уже обрабатывался. Сформируйте новое меню.", 409)
    throttle(f"menu:{req.user.pk}", 5, 3600)
    event(req.user, "menu_generation_started")
    try:
        result = generate_menu(req.user, d, request_id)
    except Problem:
        event(req.user, "menu_generation_failed")
        raise
    event(req.user, "menu_generation_completed")
    return result


@endpoint("POST")
def menu_feedback(req, generation_id):
    d = body(req)
    with transaction.atomic():
        generation = get_object_or_404(
            MenuGeneration.objects.select_for_update(), user=req.user, pk=valid_id(generation_id),
            status=MenuGeneration.Status.COMPLETED,
        )
        action = d.get("action")
        if action in ("accept", "reject"):
            if generation.accepted is not None:
                raise Problem("Решение по этому меню уже сохранено.", 409)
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
