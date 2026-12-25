from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.http import urlsafe_base64_decode

from nutrition.models import Favorite, Food
from studio.meals import MEAL_LABELS
from studio.models import Conversation, Notice, Profile
from studio.services.common import Problem, body, choice, endpoint, event, number, profile, title
from studio.services.menu_preferences import validate_setup, weight_goal
from studio.services import micros
from studio.services.targets import estimate, macro_targets, manual, plan

User = get_user_model()
GOALS = ("healthy", "lose", "gain")
DIETS = ("Без специальных ограничений", "Вегетарианское", "Веганское", "Пескетарианское", "Другое")
DEFAULT_PREFS = {"enabled": True, "motivation": True, "frequency": 2}


def throttle(key, limit, seconds):
    if cache.add(key, 1, seconds):
        return
    if cache.incr(key) > limit:
        raise Problem("Слишком много запросов. Попробуйте позже.", 429)


@endpoint("POST", public=True)
def account(req, action):
    d = body(req)
    throttle(f"auth:{action}:{req.META.get('REMOTE_ADDR')}", 20, 600)
    email = str(d.get("email", "")).strip().casefold()
    password = str(d.get("password", ""))
    if action == "register":
        try:
            validate_email(email)
            name = title(d.get("name"), "Имя", 80)
            if len(email) > 150 or password != d.get("confirm") or d.get("consent") is not True:
                raise Problem("Проверьте email, подтверждение пароля и согласие.")
            user = User(username=email, email=email, first_name=name)
            validate_password(password, user)
            with transaction.atomic():
                user.set_password(password)
                user.save()
                Profile.objects.create(user=user, answers={"name": name}, consent_at=timezone.now())
                event(user, "registration_completed")
        except ValidationError as exc:
            raise Problem(" ".join(exc.messages))
        except IntegrityError:
            raise Problem("Аккаунт с таким адресом уже существует.", 409)
        login(req, user)
    elif action == "login":
        login_name = email if "@" in email else str(d.get("email", "")).strip()
        user = authenticate(req, username=login_name, password=password)
        if not user:
            raise Problem("Проверьте адрес и пароль.", 400)
        login(req, user)
    elif action == "reset":
        form = PasswordResetForm({"email": email})
        if not form.is_valid():
            raise Problem("Проверьте адрес почты.")
        try:
            form.save(
                request=req,
                subject_template_name="studio/reset_subject.txt",
                email_template_name="studio/reset_email.txt",
            )
        except OSError:
            raise Problem("Почта временно недоступна. Попробуйте позже.", 503)
        return {"sent": True}
    elif action == "password":
        try:
            user = User.objects.get(pk=urlsafe_base64_decode(d.get("uid", "")).decode())
        except (ValueError, UnicodeError, User.DoesNotExist):
            raise Problem("Ссылка недействительна.")
        if not default_token_generator.check_token(user, str(d.get("token", ""))):
            raise Problem("Срок действия ссылки истёк. Запросите новую.")
        form = SetPasswordForm(user, {"new_password1": password, "new_password2": d.get("confirm")})
        if not form.is_valid():
            raise Problem(" ".join(str(x) for errors in form.errors.values() for x in errors))
        form.save()
        return {"next": "/login"}
    elif action == "logout":
        logout(req)
        return {"next": "/"}
    else:
        raise Problem("Действие не найдено.", 404)
    return {"next": "/dashboard" if profile(req.user).complete else "/onboarding"}


def validated_strings(values):
    if not isinstance(values, list) or len(values) > 100:
        raise Problem("Проверьте список продуктов.")
    return list(dict.fromkeys(title(v, "Название", 120) for v in values))


def validate_step(step, d, existing):
    if step == 1:
        return {
            "name": title(d.get("name"), "Имя", 80),
            "age": number(d.get("age"), 18, 110, "Возраст", integer=True),
            "sex": choice(d.get("sex"), ("male", "female", "unspecified")),
        }
    if step == 2:
        return {
            "height": number(d.get("height"), 100, 250, "Рост"),
            "weight": number(d.get("weight"), 30, 350, "Вес"),
        }
    if step == 3:
        return {"goal": choice(d.get("goal"), GOALS)}
    if step == 4:
        return {
            "activity": number(d.get("activity"), 0, 4, "Активность", integer=True),
            "meals": number(d["meals"], 1, 16, "Приёмы пищи", integer=True) if d.get("meals") else None,
        }
    if step in (5, 6):
        key, other = ("likes", "dislikes") if step == 5 else ("dislikes", "likes")
        values = validated_strings(d.get(key, []))
        if {x.casefold() for x in values} & {x.casefold() for x in existing.get(other, [])}:
            raise Problem("Продукт уже выбран в противоположном списке. Уточните предпочтение.")
        return {key: values}
    if step == 7:
        return {
            "allergens": validated_strings(d.get("allergens", [])),
            "diet": choice(d.get("diet"), DIETS),
        }
    raise Problem("Шаг не найден.")


def profile_data(p):
    estimated = estimate(p.answers) if p.step >= 5 else {}
    if estimated and not p.targets.get("kcal"):
        calculated_macros = {k: estimated[k] for k in ("protein", "fat", "carbs")}
    else:
        calculated_macros = macro_targets(p.targets.get("kcal") or 2000)
    return {
        "answers": {k: v for k, v in p.answers.items() if k not in ("cycleEnabled", "cycleStart", "cycleLength")},
        "targets": p.targets,
        "microTargets": micros.daily_targets(p.micro_targets),
        "estimate": estimated,
        "calculatedMacroTargets": calculated_macros,
        "plan": plan(p.answers) if p.step >= 5 else {},
        "step": p.step,
        "complete": p.complete,
        "preferences": {**DEFAULT_PREFS, **p.preferences},
        "email": p.user.email,
        "hasAvatar": bool(p.avatar),
    }


@endpoint("GET", "POST", onboarding=True)
def personal(req):
    p = profile(req.user)
    if req.method == "GET":
        return profile_data(p)
    d = body(req)
    with transaction.atomic():
        p = Profile.objects.select_for_update().get(pk=p.pk)
        previous_likes = set(p.answers.get("likes", []))
        action = d.get("action")
        if action == "step":
            step = number(d.get("step"), 1, 8, "Шаг", integer=True)
            if step > p.step or p.complete:
                raise Problem("Обновите страницу и продолжите с сохранённого шага.", 409)
            if step < 8:
                if step == p.step == 1:
                    event(req.user, "onboarding_started")
                p.answers.update(validate_step(step, d, p.answers))
                p.step = max(p.step, step + 1)
            else:
                p.targets = manual(d.get("targets")) if d.get("manual") else plan(p.answers)
                if p.answers.get("goal") != "healthy" and not (
                    d.get("manual") or d.get("useMaintenance") is True
                ):
                    p.targets = {}
                p.complete = True
                if p.targets:
                    event(req.user, "nutrition_target_calculated")
                event(req.user, "onboarding_completed")
        elif not p.complete:
            raise Problem("Завершите анкету.", 403)
        elif action == "tastes":
            answers = dict(p.answers)
            if "likes" in d and "dislikes" in d:
                answers["dislikes"] = []
                for step in (5, 6):
                    answers.update(validate_step(step, d, answers))
            if "nevers" in d:
                # «Не употребляю» — строгий запрет, приоритет над вкусами.
                answers["nevers"] = validated_strings(d.get("nevers", []))
                banned = {x.casefold() for x in answers["nevers"]}
                for key in ("likes", "dislikes"):
                    answers[key] = [v for v in answers.get(key, []) if v.casefold() not in banned]
            if "diet" in d:
                answers.update(validate_step(7, {"allergens": answers.get("allergens", []), **d}, answers))
            if "goal" in d:
                answers.update(validate_step(3, d, answers))
                if "weightGoal" in d:
                    setup = answers.setdefault("menuSetup", {})
                    setup.pop("weightGoal", None)
                    setup.pop("pace", None)
                    setup.update(weight_goal(d, answers))
            p.answers = answers
        elif action == "menuSetup":
            p.answers["menuSetup"] = validate_setup(d.get("setup"), p.answers)
        elif action == "microTargets":
            p.micro_targets = micros.clean(d.get("values", {}), targets=True)
        elif action == "meals":
            p.answers["meals"] = number(d.get("meals"), 1, 16, "Приёмы пищи", integer=True)
        elif action == "renameMeal":
            key = choice(d.get("meal"), MEAL_LABELS)
            label = title(d.get("name"), "Название приёма пищи", 60)
            p.answers.setdefault("mealNames", {})[key] = label
        elif action == "edit":
            answers = dict(p.answers)
            # The personal-details tab never overwrites newer results of dish ratings.
            for step in range(1, 5 if d.get("detailsOnly") is True else 8):
                # Preferences can be moved between lists in a single edit.
                if step == 5:
                    answers["dislikes"] = []
                answers.update(validate_step(step, d, answers))
            p.answers = answers
            if d.get("targetMode") == "estimate":
                # Пересчёт плана по новым данным анкеты, в том числе по новой цели.
                p.targets = plan(answers)
                if not p.targets:
                    raise Problem("Для указанных параметров нет общей оценки. Задайте цели вручную.")
                if p.targets:
                    event(req.user, "nutrition_target_calculated")
            elif d.get("targetMode") == "manual":
                p.targets = manual(d.get("targets"))
        elif action == "preferences":
            enabled = d.get("enabled") is True
            if p.preferences.get("enabled", True) and not enabled:
                event(req.user, "agent_disabled")
            p.preferences = {
                "enabled": enabled,
                "motivation": d.get("motivation") is True,
                "frequency": number(d.get("frequency"), 1, 2, "Частота", integer=True),
            }
        elif action == "clear":
            Conversation.objects.filter(user=req.user).delete()
            Notice.objects.filter(user=req.user).delete()
        elif action == "delete":
            if not req.user.check_password(str(d.get("password", ""))):
                raise Problem("Для удаления введите пароль аккаунта.")
            user = req.user
            logout(req)
            user.delete()
            return {"next": "/"}
        else:
            raise Problem("Неизвестное действие.")
        added_likes = set(p.answers.get("likes", [])) - previous_likes
        if added_likes:
            foods = Food.available(req.user).filter(name__in=added_likes)
            Favorite.objects.bulk_create(
                [Favorite(user=req.user, food=f) for f in foods], ignore_conflicts=True
            )
        if "menuSetup" in p.answers and action in ("edit", "tastes"):
            setup = p.answers["menuSetup"]
            target = setup.get("weightGoal")
            goal = p.answers.get("goal")
            current = p.answers.get("weight")
            if target and not (goal == "lose" and target < current or goal == "gain" and target > current):
                setup.pop("weightGoal", None)
                setup.pop("pace", None)
            if action == "edit" and d.get("targetMode") in ("estimate", "manual"):
                setup.pop("targets", None)
        p.save()
        req.user.first_name = p.answers.get("name", req.user.first_name)
        req.user.save(update_fields=["first_name"])
    return profile_data(p)
