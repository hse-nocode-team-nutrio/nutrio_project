import json
import os
import re
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from studio.kitchen import day_data
from studio.services.common import Problem
from studio.services.knowledge import retrieve
from studio.services import context as agent_context
from studio.services import factsheets, medline
from studio.services.providers import send


PERSONAL = re.compile(
    r"дневник|мой день|моего дня|мои показатели|мо[ийяёе]\w* (?:кбжу|рацион|запис|норм|ужин|обед|завтрак)"
    r"|я (?:уже )?(?:съе|ел|пое|получ|записа|набрал)"
    r"|мне осталось|сколько (?:мне |у меня )?осталось|сколько у меня|у меня (?:за|сегодня|вчера)"
    r"|(?:сегодня|вчера|за день).*?(?:ккал|калори|белк|белок|съе)"
    r"|(?:ккал|калори|белка|углеводов|жиров).*?(?:за день|вчера|сегодня)"
)
THEORY = re.compile(r"что (?:это |такое |такой )|зачем|почему|для чего|в каких|где содерж|чем отлич|объясни[, ]+(?:что|зачем)|источники")
MICRO = re.compile(r"клетчат|витамин|биотин|фолат|желез|кальци|магни|b\d|в\d")
MEDICAL = re.compile(r"диагноз|лечить|лечение|дозировк|назначь|какую дозу|сколько таблеток")
FOLLOWUP = re.compile(r"^(?:а (?:сколько|где|почему|как|в чем)|а (?:он|она|они)|а подробнее|объясни подробнее|подробнее|приведи пример|поясни|а источники)\b")


def display(value):
    return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def day_summary(user, day, question):
    daily = day_data(user, day)
    date = day.strftime("%d.%m.%Y")
    if daily["logs"]:
        totals = daily["totals"]
        lines = [f"По записям за {date}: {display(totals['kcal'])} ккал. "
                 f"Белки — {display(totals['protein'])} г, жиры — {display(totals['fat'])} г, "
                 f"углеводы — {display(totals['carbs'])} г."]
        if goal := daily["targets"].get("kcal"):
            delta = goal - totals["kcal"]
            label = "До цели осталось" if delta > 0 else "Сверх цели записано"
            lines.append(f"{label} {display(abs(delta))} ккал." if delta else "Дневная цель по энергии достигнута.")
        if re.search(r"блюд|при[её]м|что я|что было|запис|объясни мой день", question):
            lines.append("В дневнике: " + ", ".join(r["name"] for r in daily["logs"][:8]) + ".")
    else:
        lines = [f"За {date} в дневнике пока нет записей. После добавления блюда здесь появятся итоги КБЖУ."]
    if MICRO.search(question):
        lines.append("В этой версии Nutrio в записях есть только КБЖУ. Количество клетчатки, витаминов и минералов за день не рассчитывается.")
    if "недел" in question or "истори" in question:
        lines.append("Энергия по записям за семь дней: " + ", ".join(
            f"{r['day'][8:]}.{r['day'][5:7]} — " + (f"{display(r['value'])} ккал" if r["value"] is not None else "нет записей")
            for r in daily["week"]) + ".")
    return " ".join(lines)


def answer(user, question, history, *, day=None, proactive=False):
    q = question.casefold()
    previous = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    followup = bool(previous and FOLLOWUP.search(q))
    lookup = previous + " " + question if followup else question
    personal = agent_context.is_personal(q, previous.casefold() if followup else "")
    if MEDICAL.search(q):
        return "Я могу объяснить термины и состав продуктов. Индивидуальное лечение и дозировки стоит обсудить с врачом.", []
    day = day or timezone.localdate()
    if "вчера" in q:
        day = timezone.localdate() - timedelta(days=2 if "позавчера" in q else 1)
    elif "сегодня" in q:
        day = timezone.localdate()

    personal_data = agent_context.build_personal_context(user, question, day) if personal else None
    docs = retrieve(lookup)[0] if not personal or THEORY.search(q) else []
    prompt = (settings.BASE_DIR / "prompts" / "agent_system_prompt.md").read_text(encoding="utf-8")
    if proactive:
        prompt += "\nОтветь одним коротким предложением."
    query = {"question": question}
    if followup and not personal:
        query["previous_question"] = previous
    history_payload = [
        {"role": row["role"], "content": row["content"]}
        for row in history[-6:]
        if personal and row.get("role") in {"user", "assistant"}
    ]
    search_allowed = not personal or bool(THEORY.search(q))

    local = docs[:2]
    unavailable_catalogs = []
    unavailable = (
        "Для персонального ответа нужна подключённая модель OpenRouter."
        if personal else "Для поиска по официальным источникам нужна подключённая модель."
    )
    if os.getenv("AI_API_URL") and os.getenv("AI_MODEL"):
        try:
            decision = grounded_reply(
                prompt, query, docs, search_allowed=search_allowed,
                personal_context=personal_data, history=history_payload,
            )
            if "search" in decision and search_allowed:
                local = []  # The model already found these excerpts insufficient.
                topic = decision["search"]
                try:
                    online = medline.search(topic)
                except Problem:
                    online = []
                    unavailable_catalogs.append("MedlinePlus")
                if online:
                    docs = docs + online
                    decision = grounded_reply(
                        prompt, query, docs, search_allowed=True,
                        personal_context=personal_data, history=history_payload,
                    )
                cited = cited_rows(decision, docs)
                complete = decision.get("answer") and decision.get("complete", True)
                if (not complete or not cited or not requested_sources_present(q, cited)) and "social" not in decision:
                    refined = decision.get("search") or topic
                    additional, errors = factsheets.search(refined)
                    unavailable_catalogs.extend(errors)
                    docs = docs + additional
                    if docs:
                        decision = grounded_reply(
                            prompt, query, docs, search_allowed=False,
                            personal_context=personal_data, history=history_payload,
                        )
            if isinstance(decision.get("social"), str):
                return decision["social"], []
            cited = cited_rows(decision, docs)
            text = decision.get("answer")
            if personal and isinstance(text, str) and text.strip():
                return text.strip(), public_sources(cited)
            if cited and requested_sources_present(q, cited) and isinstance(text, str) and text.strip():
                return text.strip(), public_sources(cited)
            missing = "В проверенных материалах не нашлось достаточно сведений для ответа на этот вопрос."
            if unavailable_catalogs:
                missing += " Не удалось проверить: " + ", ".join(unavailable_catalogs) + ". Попробуйте позже."
            return missing, []
        except Problem as exc:
            unavailable = exc.message

    summary = day_summary(user, day, lookup.casefold()) if personal and PERSONAL.search(q) else ""
    # An offline answer can quote a local note. Online hits are unverified until
    # the model selects the ones that actually support its answer.
    if local:
        fallback = " Из локального справочника:\n" + "\n\n".join(row["text"] for row in local)
        return combine(summary, unavailable + fallback), public_sources(local)
    if summary:
        return combine(summary, unavailable), []
    raise Problem(unavailable, 503)


def combine(summary, response):
    return "\n\n".join(part for part in (summary, response.strip()) if part)


def cited_rows(decision, docs):
    used = decision.get("used")
    return [row for row in docs if isinstance(used, list) and row["id"] in used]


def requested_sources_present(question, cited):
    urls = [row.get("url", "") for row in cited]
    if re.search(r"\b(?:воз|who)\b", question) and not any("who.int/" in u for u in urls):
        return False
    if re.search(r"\bniddk\b", question):
        return any("niddk.nih.gov/" in u for u in urls)
    return not re.search(r"\bnih\b", question) or any(".nih.gov/" in u for u in urls)


def public_sources(rows):
    return [{key: row[key] for key in ("id", "title", "url", "version")} for row in rows]


def grounded_reply(prompt, query, docs, *, search_allowed, personal_context=None, history=None):
    context = {**query, "search_allowed": search_allowed,
               "references": [{key: row[key] for key in ("id", "title", "text")} for row in docs]}
    if personal_context is not None:
        context["personal_context"] = personal_context
    messages = [{"role": "system", "content": prompt}]
    messages.extend(history or [])
    messages.append({"role": "user", "content": json.dumps(context, ensure_ascii=False)})
    payload = {"model": os.environ["AI_MODEL"], "max_tokens": 2400, "messages": messages}
    if os.environ["AI_MODEL"] == "nvidia/nemotron-3.5-super-vl:free":
        payload["reasoning"] = {"enabled": False}
        payload["response_format"] = {"type": "json_object"}
    result = send("AI_API", json.dumps(payload).encode(), "application/json")
    try:
        choice = result["choices"][0]
        if choice.get("finish_reason") == "length":
            raise Problem("Модель исчерпала лимит длины до формирования ответа.", 502)
        value = choice["message"]["content"].strip()
        decision = json.loads(value.removeprefix("```json").removeprefix("```").removesuffix("```").strip())
        if not isinstance(decision, dict) or not any(k in decision for k in ("answer", "social", "insufficient", "search")):
            raise ValueError
        return decision
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise Problem("Не удалось прочитать ответ модели. Попробуйте ещё раз.", 502)
