import { allergyTiles, readAllergies, tasteProfile, tasteSummary, goalDetails } from "./tastes.js";
import { bindPickers, pickerMarkup } from "./preferences.js";
import { profileCard, editTargets } from "./micros.js";
import {
  $,
  $$,
  root,
  page,
  e,
  api,
  head,
  field,
  errors,
  submit,
  btn,
  link,
  formSubmit,
  select,
  check,
  activityLabels,
  goalLabels,
  diets,
  same,
  goalsFields,
  goalValues,
  metrics,
  toast,
  confirmAction,
  modal,
  closeModal,
  face,
  fmt,
} from "./ui.js";

export function auth() {
  const register = page === "register",
    forgot = page === "forgot",
    reset = page === "reset";
  const heading = {
    register: "Начнём знакомство",
    login: "С возвращением",
    forgot: "Восстановление пароля",
    reset: "Новый пароль",
  }[page];
  root.innerHTML = `<section class="card">${head(heading, register ? "Создайте аккаунт, чтобы сохранить персональный дневник." : forgot ? "Мы отправим ссылку для смены пароля." : "", "Nutrio")}<form class="stack">
  ${register ? field("name", "Имя", "", "text", 'required maxlength="80" autocomplete="given-name"') : ""}
  ${reset ? "" : field("email", "Электронная почта", "", page === "login" ? "text" : "email", 'required autocomplete="email" maxlength="150"')}
  ${forgot ? "" : field("password", reset ? "Новый пароль" : "Пароль", "", "password", register || reset ? 'required minlength="8" autocomplete="new-password"' : 'required autocomplete="current-password"')}
  ${register || reset ? field("confirm", "Повторите пароль", "", "password", 'required autocomplete="new-password"') : ""}
  ${register ? `<p class="hint">Профиль, предпочтения и записи хранятся в личном аккаунте. Вы можете удалить их в настройках.</p>${check("consent", "Согласен на обработку введённых данных для работы приложения")}` : ""}
  ${errors}<div class="actions">${submit(register ? "Зарегистрироваться" : forgot ? "Отправить ссылку" : reset ? "Сохранить пароль" : "Войти")}${page === "login" ? link("/forgot", "Забыли пароль?", "ghost") : ""}</div></form><hr class="divider">${register ? link("/login", "Уже есть аккаунт? Войти", "ghost") : link(page === "login" ? "/register" : "/login", page === "login" ? "Создать аккаунт" : "Вернуться к входу", "ghost")}</section>`;
  formSubmit($("form", root), async (d) => {
    d.consent = d.consent === "on";
    if (reset) {
      [, , d.uid, d.token] = location.pathname.split("/");
    }
    const result = await api(
      "/api/auth/" + (reset ? "password" : forgot ? "reset" : page),
      d,
    );
    if (result.sent) {
      root.innerHTML = `<div class="card stack"><h1>Проверьте почту</h1><p>Если аккаунт существует, ссылка для смены пароля отправлена.</p>${link("/login", "Вернуться к входу", "primary")}</div>`;
    } else location.assign(result.next);
  });
}
const stepTitles = [
  "Давайте познакомимся",
  "Расскажите немного о себе",
  "Чего вы хотите достичь?",
  "Как проходит ваш обычный день?",
  "Что вы любите есть?",
  "Что вы предпочитаете не есть?",
  "Есть ли у вас пищевые ограничения?",
  "Ваш персональный профиль готов",
];
const hints = [
  "Для взрослых от 18 лет. Имя появится в вашем дневнике.",
  "Рост и вес нужны для ориентировочного расчёта расхода энергии в покое.",
  "Цель можно изменить позже в профиле.",
  "Выберите описание, близкое к вашей обычной неделе.",
  "Нажмите на блюдо или введите своё название. Чтобы пропустить шаг, нажмите «Продолжить».",
  "Любимые блюда скрыты. Отметьте то, что не любите, или нажмите «Продолжить».",
  "Аллергии учитываются отдельно от вкусовых предпочтений.",
  "Проверьте данные и подтвердите ориентиры.",
];
const choices = (name, items, selected) =>
  `<div class="choices">${items.map(([v, label, h]) => `<label class="choice"><input type="radio" name="${name}" value="${v}" required ${String(v) === String(selected) ? "checked" : ""}><span><b>${e(label)}</b><small>${e(h)}</small></span></label>`).join("")}</div>`;
function basics(a) {
  return `${field("name", "Имя", a.name, "text", 'required maxlength="80"')}<div class="form-grid">${field("age", "Возраст, лет", a.age, "number", 'required min="18" max="110"')}${select(
    "sex",
    "Пол для расчёта",
    [
      ["unspecified", "Предпочитаю не указывать"],
      ["female", "Женский"],
      ["male", "Мужской"],
    ],
    a.sex,
  )}</div>`;
}
function physical(a) {
  return `<div class="form-grid">${field("height", "Рост, см", a.height, "number", 'required min="100" max="250" step="0.1"')}${field("weight", "Вес, кг", a.weight, "number", 'required min="30" max="350" step="0.1"')}</div>`;
}
// Пояснение, как посчитан план: расход и поправка на цель.
function planNote(a, plan) {
  const base = `Расход в покое ${fmt(plan.bmr, 0)} ккал, с активностью ${fmt(plan.tdee, 0)} ккал в день.`;
  if (a.goal === "lose")
    return `${base} Для снижения веса план на 15% меньше (но не ниже расхода в покое и не ниже 1200 ккал). Это общий ориентир, а не назначение специалиста.`;
  if (a.goal === "gain") return `${base} Для набора веса план на 10% больше. Это общий ориентир, а не назначение специалиста.`;
  return `${base} Для здорового питания план равен расходу.`;
}
export async function onboarding() {
  let p = await api("/api/profile"),
    step = p.step;
  const drafts = {};
  function show() {
    const a = p.answers;
    const preference = step === 5 ? "likes" : step === 6 ? "dislikes" : null;
    const diet = select("diet", "Тип питания", same(diets), a.diet);
    const goalDesc = [
      "Хочу питаться разнообразно и формировать полезные привычки.",
      "Хочу постепенно двигаться к комфортному для себя весу.",
      "Хочу увеличить массу тела и поддерживать достаточное питание.",
    ];
    let content;
    switch (step) {
      case 1:
        content = basics(a);
        break;
      case 2:
        content = physical(a);
        break;
      case 3:
        content = choices(
          "goal",
          Object.entries(goalLabels).map(([k, l], i) => [k, l, goalDesc[i]]),
          a.goal || "healthy",
        );
        break;
      case 4:
        content =
          choices(
            "activity",
            activityLabels.map((l, i) => [
              i,
              l,
              [
                "Большая часть дня сидя",
                "Небольшие прогулки",
                "Регулярные нагрузки несколько раз в неделю",
                "Много движения каждый день",
                "Интенсивные тренировки или физический труд",
              ][i],
            ]),
            a.activity,
          ) +
          field(
            "meals",
            "Приёмов пищи в день (по желанию)",
            a.meals,
            "number",
            'min="1" max="16"',
          );
        break;
      case 5:
      case 6:
        content = pickerMarkup(preference);
        break;
      case 7:
        content = `${allergyTiles(a)}${check("noAllergy", "Нет известных аллергий", a.allergens?.length === 0)}${diet}`;
        break;
      case 8:
        content = `<p><b>${e(a.name)}</b> · Цель питания — ${e(goalLabels[a.goal])}</p>
          <div class="pref-summary">
            <p><b>Люблю</b> — ${e(a.likes?.join(", ") || "не указано")}</p>
            <p><b>Не люблю</b> — ${e(a.dislikes?.join(", ") || "не указано")}</p>
            <p><b>Аллергены</b> — ${e(a.allergens?.join(", ") || "не указаны")}</p>
            <p><b>Тип питания</b> — ${e(a.diet)}</p>
          </div>
          ${p.plan.kcal ? `<h3>План на день</h3>${metrics(p.plan)}<p class="hint">${e(planNote(a, p.plan))}</p>` : '<p class="warn">Для указанных параметров нет общей оценки.</p>'}
          ${!p.plan.kcal ? '<p class="hint">Цель питания сохранится. Дневные ориентиры КБЖУ можно задать сейчас или позже в профиле.</p>' : ""}
          ${a.goal !== "healthy" && p.plan.kcal ? check("useMaintenance", "Использовать этот план", true) : ""}
          ${check("manual", "Задать индивидуальные ориентиры")}<div id="own-targets" hidden>${goalsFields(p.plan)}</div>`;
    }
    root.innerHTML = `<section class="card stack"><div class="between"><span class="tag">Персональная анкета</span><small>Шаг ${step} из 8</small></div><progress aria-label="Заполнение анкеты" aria-valuetext="Шаг ${step} из 8" value="${step}" max="8"></progress>${head(stepTitles[step - 1], hints[step - 1])}<form class="stack">${content}${errors}<div class="between">${step > 1 ? btn("back", "Назад", "outline") : btn("leave", "Выйти", "ghost")}${submit(step === 8 ? "Перейти к дневнику питания" : "Продолжить")}</div></form></section>`;
    const values = preference && bindPickers({ ...a, ...drafts });
    if (step === 1)
      $("#leave").onclick = async () => {
        await api("/api/auth/logout", {});
        location.assign("/");
      };
    if (step > 1)
      $("#back").onclick = () => {
        if ($("form", root).dataset.busy) return;
        if (preference) drafts[preference] = values(preference);
        step--;
        show();
        window.scrollTo(0, 0);
      };
    if (step === 7) {
      const none = $("[name=noAllergy]");
      none.onchange = () => {
        if (!none.checked) return;
        $$("[name=allergy]").forEach(box => box.checked = false);
        $("[name=other]").value = "";
      };
      $$("[name=allergy], [name=other]").forEach(input => input.oninput = () => none.checked = false);
    }
    if (step === 8) {
      const maintenance = $("[name=useMaintenance]");
      $("[name=manual]").onchange = (ev) => {
        $("#own-targets").hidden = !ev.target.checked;
        if (maintenance && ev.target.checked) maintenance.checked = false;
      };
      if (maintenance) maintenance.onchange = () => {
        if (maintenance.checked) {
          $("[name=manual]").checked = false;
          $("#own-targets").hidden = true;
        }
      };
    }
    formSubmit($("form", root), async (d) => {
      if (preference) d[preference] = values(preference);
      if (step === 7) d.allergens = readAllergies();
      d.manual = d.manual === "on";
      d.useMaintenance = d.useMaintenance === "on";
      d.targets = goalValues(d);
      p = await api("/api/profile", { ...d, step, action: "step" });
      if (preference) delete drafts[preference];
      if (p.complete) location.assign("/dashboard");
      else {
        step++;
        show();
        window.scrollTo(0, 0);
      }
    });
  }
  show();
}
export async function personal() {
  const p = await api("/api/profile"),
    a = p.answers;
  if (page === "settings") {
    const prefs = p.preferences;
    root.innerHTML = `${head("Настройки", "Управляйте подсказками, историей и личными данными.")}<div class="split"><form class="card stack"><div class="line">${face}<h2>Ваш ИИ-нутрициолог</h2></div>${check("enabled", "Активный помощник", prefs.enabled)}${check("motivation", "Мотивационные сообщения", prefs.motivation)}${select(
      "frequency",
      "Частота сообщений",
      [
        [1, "До одного в день"],
        [2, "До двух в день"],
      ],
      prefs.frequency,
    )}${errors}${submit("Сохранить настройки")}</form><section class="card stack"><h2>Конфиденциальность</h2><p>Фото обрабатывается для одного запроса. В аналитике хранятся только типы событий.</p>${btn("clear", "Очистить историю Nutrio")}${btn("logout", "Выйти из аккаунта", "outline", "logout")}${btn("delete", "Удалить аккаунт", "danger")}${$("#sidenav")?.dataset.analytics ? link("/admin/analytics", "Продуктовая аналитика", "ghost") : ""}</section></div>`;
    formSubmit($("form", root), async (d) => {
      await api("/api/profile", {
        ...d,
        action: "preferences",
        enabled: !!d.enabled,
        motivation: !!d.motivation,
      });
      toast("Настройки сохранены");
    });
    $("#clear").onclick = () =>
      confirmAction(
        "Очистить историю?",
        "Будут удалены диалоги и история инициативных сообщений.",
        () => api("/api/profile", { action: "clear" }),
      );
    $("#logout").onclick = async () => {
      await api("/api/auth/logout", {});
      location.assign("/");
    };
    $("#delete").onclick = () => {
      const m = modal(
        "Удалить аккаунт?",
        `<form class="stack"><p>Профиль, дневник, рецепты и история будут удалены. Это действие необратимо.</p>${field("password", "Подтвердите пароль", "", "password", 'required autocomplete="current-password"')}${errors}${submit("Удалить мои данные")}</form>`,
      );
      formSubmit($("form", m), async (d) => {
        await api("/api/profile", { ...d, action: "delete" });
        closeModal();
        location.assign("/");
      });
    };
    return;
  }
  const tastes = new URLSearchParams(location.search).get("tab") === "tastes";
  const header = `${head("Личный профиль", p.email)}<nav class="actions profile-tabs">
    ${link("/profile", "Мои данные", tastes ? "outline" : "primary")}
    ${link("/profile?tab=tastes", "Предпочтения", tastes ? "primary" : "outline")}</nav>`;
  if (tastes) return tasteProfile(a, header);
  root.innerHTML = `${header}<section class="card avatar-editor"><span class="avatar">${p.hasAvatar ? '<img src="/api/profile/avatar" alt="Фото профиля">' : e((a.name || "Я").slice(0, 1))}</span><div>${btn("choose-avatar", p.hasAvatar ? "Заменить фото профиля" : "Добавить фото профиля", "outline small", "upload")}<input type="file" id="avatar-file" accept="image/jpeg,image/png,image/webp" hidden><small>JPEG, PNG или WebP · до 8 МБ</small></div></section><div class="split"><form class="card stack"><h2>Анкета</h2>${basics(a)}${physical(a)}${select("goal", "Цель питания", Object.entries(goalLabels), a.goal)}${select(
    "activity",
    "Уровень активности",
    activityLabels.map((v, i) => [i, v]),
    a.activity,
  )}${field("meals", "Приёмов пищи в день", a.meals, "number", 'min="1" max="16"')}${select(
    "targetMode",
    "Дневные ориентиры КБЖУ",
    [
      ["keep", "Оставить без изменений"],
      ["estimate", "Пересчитать план по анкете и цели"],
      ["manual", "Задать КБЖУ вручную"],
    ],
    "keep",
  )}<div id="own-targets" hidden>${goalsFields(p.targets)}</div>${errors}${submit("Сохранить профиль")}</form><div class="stack"><section class="card stack"><h2>Моя цель</h2><p class="tag">${e(goalLabels[a.goal] || "Не указана")}</p>${goalDetails(a)}<h3 id="my-plan">Мой план на день</h3>${p.targets?.kcal ? metrics(p.targets) : '<p class="hint">КБЖУ пока не заданы, поэтому дневник показывает только оценку по анкете.</p>'}${p.plan.kcal ? `<p class="hint">По анкете сейчас (цель: ${e(goalLabels[a.goal] || "")}) выходит ${fmt(p.plan.kcal, 0)} ккал. ${e(planNote(a, p.plan))}</p>` : '<p class="hint">Для указанных параметров нет общей оценки, план можно задать вручную.</p>'}${p.plan.kcal ? btn("recalc-plan", "Пересчитать план", "primary small") : ""}<small class="muted">Поменяли цель, вес или активность? Измените анкету слева, нажмите «Пересчитать план», и план обновится.</small>${link("/foods?tab=recipes", "Мои блюда")} ${link("/settings", "Открыть настройки")}</section><section class="card stack">${tasteSummary(a)}${link("/profile?tab=tastes","Изменить предпочтения","outline")}</section>${profileCard(p.microTargets)}</div></div>`;
  $("#edit-micro-targets").onclick = () => editTargets(p.microTargets, personal);
  if (location.hash === "#micro-targets") $("#micro-targets").scrollIntoView();
  $("#choose-avatar").onclick = () => $("#avatar-file").click();
  $("#avatar-file").onchange = async ev => {
    const file = ev.target.files[0];
    if (!file) return;
    const button = $("#choose-avatar");
    button.disabled = true;
    try {
      if (file.size > 8 * 1024 * 1024) throw Error("Выберите фото до 8 МБ.");
      const data = new FormData();
      data.append("image", file);
      await api("/api/profile/avatar/upload", data);
      $$(".avatar").forEach(box => {
        const img = new Image();
        img.src = "/api/profile/avatar?t=" + Date.now();
        img.alt = "Фото профиля";
        box.replaceChildren(img);
      });
      button.textContent = "Заменить фото профиля";
      toast("Фото профиля сохранено");
    } catch (ex) { toast(ex.message); }
    finally { button.disabled = false; ev.target.value = ""; }
  };
  const mode = $("[name=targetMode]");
  mode.onchange = (ev) =>
    ($("#own-targets").hidden = ev.target.value !== "manual");
  // Если поменяли то, от чего зависит план, сразу предлагаем пересчитать его при сохранении.
  ["goal", "weight", "height", "age", "sex", "activity"].forEach((n) => {
    $$("[name=" + n + "]", root).forEach((el) =>
      el.addEventListener("change", () => {
        if (mode.value === "keep") {
          mode.value = "estimate";
          toast("План пересчитается по новым данным, когда вы сохраните профиль");
        }
      }),
    );
  });
  const recalc = $("#recalc-plan");
  if (recalc)
    recalc.onclick = () =>
      confirmAction(
        "Пересчитать план?",
        "План на день посчитается заново по анкете слева, с учётом цели. Если вы меняли анкету, изменения тоже сохранятся. Прежние цели заменятся.",
        async () => {
          mode.value = "estimate";
          $("#own-targets").hidden = true;
          $("form", root).requestSubmit();
        },
      );
  formSubmit($("form", root), async (d) => {
    await api("/api/profile", {
      ...d,
      action: "edit",
      detailsOnly: true,
      targets: goalValues(d),
    });
    await personal();
    toast(d.targetMode === "estimate" ? "План пересчитан" : "Профиль сохранён");
  });
}
