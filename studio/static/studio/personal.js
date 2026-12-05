import { favoriteButton, favoritesPicker } from "./favorites.js";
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
  allergens,
  same,
  cycleFields,
  bindCycle,
  goalsFields,
  goalValues,
  metrics,
  toast,
  confirmAction,
  modal,
  closeModal,
  face,
  icon,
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
  "Выберите продукты или добавьте своё название. Этот шаг можно пропустить, нажав «Продолжить».",
  "Чтобы пропустить этот шаг, нажмите «Продолжить».",
  "Аллергии учитываются отдельно от вкусовых предпочтений.",
  "Проверьте данные и подтвердите ориентиры.",
];
const splitList = (s) =>
  String(s || "")
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean);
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
function preferencePicker() {
  return `<div class="stack"><div class="stack" id="pref-pinned" hidden></div><div class="chips" id="picked"></div>${field("search", "Поиск по каталогу", "", "search", 'autocomplete="off"')}${select("prefCategory", "Категория", [["", "Все категории"]], "")}<div class="actions">${btn("own-pref", "Добавить своё название", "soft small")}</div><div id="pref-options" class="chips"></div>${btn("more-pref", "Ещё продукты", "outline small")}</div>`;
}
async function bindPicker(selection) {
  let pageNo = 1,
    seq = 0;
  const input = $("[name=search]");
  const selected = $("#picked");
  const category = $("[name=prefCategory]");
  function draw() {
    selected.innerHTML = [...selection]
      .map(
        (v) =>
          `<button type="button" class="chip" data-remove="${e(v)}">${e(v)} ×</button>`,
      )
      .join("");
    $$("[data-remove]").forEach(
      (b) =>
        (b.onclick = () => {
          selection.delete(b.dataset.remove);
          draw();
        }),
    );
    $$("[data-pick]").forEach((b) =>
      b.setAttribute("aria-pressed", String(selection.has(b.dataset.pick))),
    );
  }
  function toggle(value) {
    selection.has(value) ? selection.delete(value) : selection.add(value);
    draw();
  }
  await favoritesPicker($("#pref-pinned"), f => toggle(f.name), () => {
    pageNo = 1;
    return search();
  });
  async function search(append = false) {
    const n = ++seq;
    const result = await api(
      "/api/foods?" +
        new URLSearchParams({
          q: input.value,
          category: category.value,
          page: pageNo,
        }),
    );
    if (n !== seq || !category.isConnected) return;
    if (category.options.length === 1)
      for (const name of result.categories)
        category.add(new Option(name, name));
    const html = result.foods
      .map(
        (f) =>
          `<span class="row"><button class="btn selectable small" type="button" data-pick="${e(f.name)}">${icon("leaf")}${e(f.name)}</button>${favoriteButton(f.id, f.name, f.favorite)}</span>`,
      )
      .join("");
    if (append) $("#pref-options").insertAdjacentHTML("beforeend", html);
    else $("#pref-options").innerHTML = html || "Совпадений нет";
    $("#more-pref").hidden = pageNo >= result.pages;
    $$("[data-pick]").forEach(
      (b) =>
        (b.onclick = () => {
          const v = b.dataset.pick;
          toggle(v);
        }),
    );
    draw();
  }
  category.onchange = input.oninput = () => {
    pageNo = 1;
    search().catch((ex) => toast(ex.message));
  };
  $("#more-pref").onclick = () => {
    pageNo++;
    search(true).catch((ex) => toast(ex.message));
  };
  $("#own-pref").onclick = () => {
    if (input.value.trim()) {
      selection.add(input.value.trim());
      input.value = "";
      draw();
      pageNo = 1;
      search();
    } else input.focus();
  };
  draw();
  await search();
}
export async function onboarding() {
  let p = await api("/api/profile"),
    step = p.step;
  async function show() {
    const a = p.answers,
      sel = new Set(a[step === 5 ? "likes" : "dislikes"] || []);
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
        content = preferencePicker();
        break;
      case 7:
        content = `<div class="form-grid">${allergens.map((v, i) => check("all" + i, v, a.allergens?.includes(v))).join("")}</div>${check("noAllergy", "Нет известных аллергий", a.allergens?.length === 0)}${field("other", "Другие аллергены через запятую", (a.allergens || []).filter((x) => !allergens.includes(x)).join(", "))}${diet}${a.sex === "female" ? cycleFields(a) : ""}`;
        break;
      case 8:
        content = `<p><b>${e(a.name)}</b> · ${e(goalLabels[a.goal])}</p><p>Любимые продукты: ${e(a.likes?.join(", ") || "не указаны")}<br>Ограничения: ${e(a.allergens?.join(", ") || "не указаны")} · ${e(a.diet)}</p>${p.estimate.kcal ? metrics(p.estimate) : '<p class="warn">Для указанных параметров нет общей оценки. Можно оставить цели пустыми или ввести ориентиры, согласованные со специалистом.</p>'}${p.estimate.kcal ? `<p class="hint">Расход в покое ${p.estimate.bmr} ккал. Ориентир поддержания — ${p.estimate.kcal} ккал/сут. Изменение веса требует индивидуальной цели.</p>` : ""}${a.goal !== "healthy" && p.estimate.kcal ? check("useMaintenance", "Использовать оценку поддержания как временный ориентир") : ""}${check("manual", "Задать индивидуальные ориентиры")}<div id="own-targets" hidden>${goalsFields(p.estimate)}</div>`;
    }
    root.innerHTML = `<section class="card stack"><div class="between"><span class="tag">Персональная анкета</span><small>Шаг ${step} из 8</small></div><progress aria-label="Заполнение анкеты" aria-valuetext="Шаг ${step} из 8" value="${step}" max="8"></progress>${head(stepTitles[step - 1], hints[step - 1])}<form class="stack">${content}${errors}<div class="between">${step > 1 ? btn("back", "Назад", "outline") : btn("leave", "Выйти", "ghost")}${submit(step === 8 ? "Перейти к дневнику питания" : "Продолжить")}</div></form></section>`;
    if (step === 1)
      $("#leave").onclick = async () => {
        await api("/api/auth/logout", {});
        location.assign("/");
      };
    if (step > 1)
      $("#back").onclick = () => {
        step--;
        show();
      };
    if (step === 7) {
      bindCycle(root);
      $("[name=noAllergy]").onchange = (ev) => {
        if (ev.target.checked) {
          allergens.forEach(
            (v, i) => ($("[name=all" + i + "]").checked = false),
          );
          $("[name=other]").value = "";
        }
      };
      allergens.forEach(
        (v, i) =>
          ($("[name=all" + i + "]").onchange = () => {
            $("[name=noAllergy]").checked = false;
          }),
      );
    }
    if (step === 8)
      $("[name=manual]").onchange = (ev) =>
        ($("#own-targets").hidden = !ev.target.checked);
    formSubmit($("form", root), async (d) => {
      if (step === 5 || step === 6)
        d[step === 5 ? "likes" : "dislikes"] = [...sel];
      if (step === 7) {
        d.allergens = [
          ...allergens.filter((_, i) => d["all" + i]),
          ...splitList(d.other),
        ];
        d.cycleEnabled = d.cycleEnabled === "on";
      }
      d.manual = d.manual === "on";
      d.useMaintenance = d.useMaintenance === "on";
      d.targets = goalValues(d);
      p = await api("/api/profile", { ...d, step, action: "step" });
      if (p.complete) location.assign("/dashboard");
      else {
        step++;
        await show();
        window.scrollTo(0, 0);
      }
    });
    if (step === 5 || step === 6) await bindPicker(sel);
  }
  await show();
}
const listField = (key, label, rows) =>
  `<label>${e(label)} (по одному в строке)<textarea name="${key}" rows="3">${e((rows || []).join("\n"))}</textarea></label>`;
const lines = (s) =>
  String(s || "")
    .split(/\r?\n/)
    .map((v) => v.trim())
    .filter(Boolean);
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
    )}<hr class="divider"><h3>Индивидуальные рекомендации</h3>${cycleFields(a)}${errors}${submit("Сохранить настройки")}</form><section class="card stack"><h2>Конфиденциальность</h2><p>Фото обрабатывается для одного запроса. В аналитике хранятся только типы событий.</p>${btn("clear", "Очистить историю Nutrio")}${btn("logout", "Выйти из аккаунта", "outline", "logout")}${btn("delete", "Удалить аккаунт", "danger")}${$("#sidenav")?.dataset.analytics ? link("/admin/analytics", "Продуктовая аналитика", "ghost") : ""}</section></div>`;
    bindCycle(root);
    formSubmit($("form", root), async (d) => {
      await api("/api/profile", {
        ...d,
        action: "preferences",
        enabled: !!d.enabled,
        motivation: !!d.motivation,
        cycleEnabled: !!d.cycleEnabled,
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
  root.innerHTML = `${head("Личный профиль", p.email)}<section class="card avatar-editor"><span class="avatar">${p.hasAvatar ? '<img src="/api/profile/avatar" alt="Фото профиля">' : e((a.name || "Я").slice(0, 1))}</span><div>${btn("choose-avatar", p.hasAvatar ? "Заменить фото профиля" : "Добавить фото профиля", "outline small", "upload")}<input type="file" id="avatar-file" accept="image/jpeg,image/png,image/webp" hidden><small>JPEG, PNG или WebP · до 8 МБ</small></div></section><div class="split"><form class="card stack"><h2>Анкета</h2>${basics(a)}${physical(a)}${select("goal", "Цель питания", Object.entries(goalLabels), a.goal)}${select(
    "activity",
    "Уровень активности",
    activityLabels.map((v, i) => [i, v]),
    a.activity,
  )}${field("meals", "Приёмов пищи в день", a.meals, "number", 'min="1" max="16"')}<fieldset><legend>Любимые продукты</legend>${preferencePicker()}</fieldset>${listField("dislikes", "Нелюбимые продукты", a.dislikes)}${listField("allergens", "Аллергены", a.allergens)}${select("diet", "Тип питания", same(diets), a.diet)}${select(
    "targetMode",
    "После изменения параметров",
    [
      ["keep", "Сохранить прежние цели"],
      ["estimate", "Пересчитать ориентиры поддержания"],
      ["manual", "Задать цели вручную"],
    ],
    "keep",
  )}<div id="own-targets" hidden>${goalsFields(p.targets)}</div>${errors}${submit("Сохранить профиль")}</form><div class="stack"><section class="card stack"><h2>Мои ориентиры</h2>${metrics(p.targets)}${link("/foods?tab=recipes", "Мои блюда")} ${link("/settings", "Открыть настройки")}</section></div></div>`;
  const liked = new Set(a.likes || []);
  await bindPicker(liked);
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
  $("[name=targetMode]").onchange = (ev) =>
    ($("#own-targets").hidden = ev.target.value !== "manual");
  formSubmit($("form", root), async (d) => {
    await api("/api/profile", {
      ...a,
      ...d,
      action: "edit",
      likes: [...liked],
      dislikes: lines(d.dislikes),
      allergens: lines(d.allergens),
      targets: goalValues(d),
    });
    await personal();
    toast("Профиль сохранён");
  });
}
