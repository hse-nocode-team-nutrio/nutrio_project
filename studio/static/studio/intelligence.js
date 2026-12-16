import {
  $,
  $$,
  root,
  page,
  e,
  api,
  head,
  errors,
  submit,
  btn,
  link,
  formSubmit,
  toast,
  confirmAction,
  face,
  icon,
  keys,
  entryPath,
  id,
  fmt,
  today,
  params,
  field,
} from "./ui.js";

export async function photo() {
  root.innerHTML = `${head("Фотоанализ", "Загрузите снимок блюда, проверьте состав и выберите порцию.")}<div class="split"><section class="card stack"><div class="drop" id="drop">${icon("upload")}<h2>Фотография блюда</h2><p class="pointer-tip">Перетащите фото или вставьте его из буфера (⌘V / Ctrl+V)</p><p class="touch-tip">Выберите изображение из галереи</p><small>JPEG, PNG, WebP · до 8 МБ</small><img id="preview" hidden alt="Предпросмотр выбранного блюда"></div><div class="actions">${btn("choose", "Загрузить фотографию", "outline", "upload")}${btn("remove-image", "Удалить", "ghost")}<input id="file" type="file" accept="image/jpeg,image/png,image/webp" hidden></div><div class="error" id="photo-error" role="alert"></div><div class="actions">${btn("analyze", "Проанализировать блюдо", "primary")}${link(entryPath("/calculator"), "Добавить вручную", "outline")}</div></section><aside class="card stack"><img class="cover" src="/static/nutrition/spring-plate.webp" alt="Образец снимка при дневном освещении"><h2>Как снять блюдо</h2><p>Поместите тарелку целиком в кадр. Снимайте сверху при ровном свете. Вес и состав после анализа можно уточнить вручную.</p></aside></div>`;
  let file = null,
    url = "",
    seq = 0;
  const preview = $("#preview"),
    err = $("#photo-error"),
    run = $("#analyze"),
    drop = $("#drop");
  function clear() {
    seq++;
    file = null;
    if (url) URL.revokeObjectURL(url);
    url = "";
    preview.hidden = true;
    preview.removeAttribute("src");
    $("#file").value = "";
    $("#choose").textContent = "Загрузить фотографию";
    run.disabled = true;
    $("#remove-image").hidden = true;
  }
  async function choose(f) {
    clear();
    err.textContent = "";
    if (!f) return;
    const n = seq;
    if (
      !["image/jpeg", "image/png", "image/webp"].includes(f.type) ||
      f.size > 8 * 1024 * 1024
    ) {
      err.textContent = "Выберите JPEG, PNG или WebP до 8 МБ.";
      return;
    }
    url = URL.createObjectURL(f);
    preview.src = url;
    try {
      await preview.decode();
      if (n !== seq) return;
      if (preview.naturalWidth * preview.naturalHeight > 20000000)
        throw Error();
      file = f;
      preview.hidden = false;
      run.disabled = false;
      $("#remove-image").hidden = false;
      $("#choose").textContent = "Заменить фотографию";
    } catch {
      if (n === seq) {
        clear();
        err.textContent =
          "Не удалось прочитать изображение. Проверьте формат и разрешение до 20 Мп.";
      }
    }
  }
  $("#choose").onclick = () => $("#file").click();
  $("#file").onchange = ev => choose(ev.target.files[0]);
  document.onpaste = ev => {
    if (!drop.isConnected) return;
    const image = Array.from(ev.clipboardData?.items || [])
      .find(item => item.kind === "file" && item.type.startsWith("image/"));
    if (!image) return;
    ev.preventDefault();
    choose(image.getAsFile());
  };
  $("#remove-image").onclick = () => {
    clear();
    err.textContent = "";
  };
  drop.ondragover = (ev) => {
    ev.preventDefault();
    drop.classList.add("drag");
  };
  drop.ondragleave = () => drop.classList.remove("drag");
  drop.ondrop = (ev) => {
    ev.preventDefault();
    drop.classList.remove("drag");
    choose(ev.dataTransfer.files[0]);
  };
  run.onclick = async () => {
    if (!file) return;
    const n = seq;
    run.disabled = true;
    run.textContent = "Обрабатывается…";
    err.textContent = "";
    try {
      const fd = new FormData();
      fd.append("image", file);
      const r = await api("/api/photo/analyze", fd);
      if (n !== seq) return;
      if (!r.isFood) {
        err.textContent = "Еда на снимке не найдена. Попробуйте другой ракурс.";
        return;
      }
      const ingredients = r.ingredients.map((row) => ({
        name: row.name,
        foodId: row.foodId,
        grams: row.weightG,
        override: true,
        per100: Object.fromEntries(
          keys.map((k, i) => {
            const val = row[["calories", "proteinG", "fatG", "carbsG"][i]];
            return [
              k,
              val != null && row.weightG > 0 ? (val * 100) / row.weightG : null,
            ];
          }),
        ),
      }));
      document.onpaste = null;
      await (
        await import("./kitchen.js")
      ).calculator({
        photo: true,
        preview: url,
        name: r.dishName,
        ingredients,
        portions: 1,
        cookedWeight: r.totalWeightG,
      });
      if (r.warnings.length) {
        const p = document.createElement("p");
        p.className = "warn";
        p.textContent = r.warnings.join(" ");
        root.prepend(p);
      }
    } catch (ex) {
      err.textContent = ex.message;
    } finally {
      if (n === seq) {
        run.disabled = false;
        run.textContent = "Проанализировать блюдо";
      }
    }
  };
  clear();
}
const questions = [
  "Составь мне личное меню на день из морепродуктов и овощей",
  "Проанализируй мой рацион за последнюю неделю",
  "Как скорректировать мои блюда под цели КБЖУ?",
  "Что такое клетчатка и в каких продуктах она есть?",
  "Объясни мои показатели КБЖУ",
];
function sourceLinks(sources = []) {
  const links = sources.filter(s => s.url?.startsWith("https://")).map(s =>
    `<a href="${e(s.url)}" target="_blank" rel="noopener noreferrer">${e(s.title)}</a>`);
  return links.length ? `<small><br>Источники: ${links.join(" · ")}</small>` : "";
}

export async function chat(requested = null, fresh = false, day = params.get("date") || today) {
  const data = await api(
    "/api/assistant/chat" + (requested ? "?id=" + requested : ""),
  );
  if (fresh || (requested == null && params.get("explain") === "1")) {
    data.id = null;
    data.messages = [];
  }
  let mode = "chat";
  let menuPollSeq = 0;

  function tabs() {
    return `<div class="segmented" role="group" aria-label="Режим ИИ-нутрициолога"><button type="button" class="btn ${mode === "chat" ? "primary" : "outline"}" id="mode-chat" aria-pressed="${mode === "chat"}">ИИ-ассистент</button><button type="button" class="btn ${mode === "menu" ? "primary" : "outline"}" id="mode-menu" aria-pressed="${mode === "menu"}">Генератор меню</button></div>`;
  }

  function bindTabs() {
    $("#mode-chat").onclick = () => { menuPollSeq++; mode = "chat"; renderChat(); };
    $("#mode-menu").onclick = async () => {
      if (mode === "menu") return;
      day = $("[name=date]")?.value || day;
      mode = "menu";
      try {
        await renderMenu();
      } catch (error) {
        mode = "chat";
        renderChat();
        toast(error.message);
      }
    };
  }

  function renderChat() {
    root.innerHTML = `${head("Мой нутрициолог", "Личный чат о питании, продуктах и вашем дневнике.")}${tabs()}<div class="split"><section class="card stack"><div class="line">${face}<div><h2>Nutrio</h2><small class="muted">Помощник по питанию</small></div></div>${!data.messages.length ? "<p>Здравствуйте! О чём вы хотите поговорить?</p>" : ""}<div class="chat-log" id="messages" role="log" aria-label="Сообщения диалога">${data.messages.map((m) => `<div class="bubble ${m.role === "user" ? "user" : ""}">${e(m.body)}${sourceLinks(m.sources)}</div>`).join("")}</div><form class="stack">${field("date", "День дневника", day, "date", "required")}<label>Сообщение<textarea name="message" rows="3" maxlength="2400" required placeholder="Напишите Nutrio…"></textarea></label><small class="muted">Для личных вопросов Nutrio передаёт модели профиль и нужные записи дневника, а для составления меню — подходящие продукты каталога. Итоги КБЖУ рассчитывает приложение. Общие ответы проверяются по MedlinePlus, ВОЗ и NIH.</small>${errors}<div class="between">${submit("Отправить")}<span id="thinking" class="muted" hidden>Готовится ответ…</span></div></form></section><aside class="card stack"><h2>Начать разговор</h2><div class="chips">${questions.map((q, i) => `<button class="chip" data-question="${i}">${e(q)}</button>`).join("")}</div><hr class="divider"><h3>История диалогов</h3><div class="stack">${data.conversations.map((c) => `<button class="textbtn" data-conv="${c.id}">${e(c.title)}</button>`).join("") || '<p class="hint">Здесь появятся сохранённые диалоги.</p>'}</div><div class="actions">${btn("new-chat", "Новый диалог", "outline small")}${btn("clear-chat", "Удалить историю", "ghost small")}</div></aside></div>`;
    bindTabs();
    const input = $("[name=message]");
    const dateInput = $("[name=date]");
    if (!requested && !fresh && params.get("explain") === "1") input.value = "Объясни мои показатели КБЖУ";
    $$("[data-question]").forEach(
      (b) =>
        (b.onclick = () => {
          input.value = questions[+b.dataset.question];
          input.focus();
        }),
    );
    $$("[data-conv]").forEach((b) => (b.onclick = () => chat(b.dataset.conv, false, dateInput.value)));
    $("#new-chat").onclick = () => chat(null, true, dateInput.value);
    $("#clear-chat").onclick = () =>
      confirmAction(
        "Удалить историю?",
        "Все сохранённые диалоги будут удалены.",
        async () => {
          await api("/api/assistant/chat", { action: "clear" });
          await chat();
        },
      );
    formSubmit($("form", root), async (d) => {
      $("#thinking").hidden = false;
      try {
        const r = await api("/api/assistant/chat", {
          id: data.id,
          message: d.message,
          date: d.date,
        });
        await chat(r.id, false, d.date);
      } finally {
        const t = $("#thinking");
        if (t) t.hidden = true;
      }
    });
  }

  function resultMarkup(result) {
    const mealsHtml = result.menu.meals.map((meal) => `
      <article class="card stack menu-meal">
        <div class="between"><div><small class="muted">${e(meal.label)}</small><h3>${e(meal.name)}</h3></div><strong>${fmt(meal.totals.kcal, 0)} ккал</strong></div>
        <ul>${meal.ingredients.map((item) => `<li>${e(item.name)} — ${fmt(item.grams, 0)} г</li>`).join("")}</ul>
        ${meal.steps?.length ? `<ol>${meal.steps.map((step) => `<li>${e(step)}</li>`).join("")}</ol>` : ""}
        <small class="muted">Б ${fmt(meal.totals.protein)} г · Ж ${fmt(meal.totals.fat)} г · У ${fmt(meal.totals.carbs)} г</small>
      </article>`).join("");
    const totals = result.totals;
    let actionHtml = "";
    if (result.accepted === null) {
      actionHtml = `<div class="actions"><button class="btn primary" id="menu-accept">Подходит, принять меню</button><button class="btn outline" id="menu-reject">Не подходит</button></div>`;
    } else if (result.accepted === true && result.rating === null) {
      actionHtml = `<form id="menu-rating" class="card stack"><h3>Оцените предложенное меню</h3><label>Оценка<select name="rating" required><option value="">Выберите оценку</option><option value="5">5 — Отлично</option><option value="4">4 — Хорошо</option><option value="3">3 — Нормально</option><option value="2">2 — Плохо</option><option value="1">1 — Очень плохо</option></select></label><label>Комментарий (необязательно)<textarea name="comment" maxlength="500" rows="2" placeholder="Что понравилось или что стоит улучшить?"></textarea></label>${errors}${submit("Отправить оценку")}</form>`;
    } else {
      actionHtml = `<p class="hint">${result.accepted ? `Спасибо! Ваша оценка: ${result.rating}/5.` : "Отказ от меню сохранён. Можно сформировать другой вариант."}</p>`;
    }
    const savedRecipes = result.accepted === true && result.savedRecipes?.length
      ? `<div class="card stack"><h3>Блюда сохранены</h3><p class="muted">Теперь их можно добавить в дневник из раздела «Мои блюда».</p><small>${result.savedRecipes.map((recipe) => e(recipe.name)).join(" · ")}</small><div class="actions">${link(entryPath("/foods?tab=recipes"), "Открыть Мои блюда", "outline small")}</div></div>`
      : "";
    return `<section class="stack" id="menu-result"><div class="between"><div><h2>Ваше меню на день</h2><p class="muted">Показатели рассчитаны Nutrio по каталогу продуктов.</p></div><span class="pill ${result.withinTarget ? "success" : "warning"}">${result.withinTarget ? "Цели соблюдены" : "Есть отклонение от целей"}</span></div><div class="grid menu-totals"><div><strong>${fmt(totals.kcal, 0)}</strong><small>ккал</small></div><div><strong>${fmt(totals.protein)}</strong><small>Белки, г</small></div><div><strong>${fmt(totals.fat)}</strong><small>Жиры, г</small></div><div><strong>${fmt(totals.carbs)}</strong><small>Углеводы, г</small></div></div><p class="hint">${result.withinTarget ? "Все четыре показателя находятся в пределах ±15% от заданных целей." : "Меню отклоняется от одной или нескольких целей более чем на 15%. Вы можете принять его или запросить другой вариант."}</p>${mealsHtml}${savedRecipes}${actionHtml}<div class="actions">${btn("menu-again", "Составить другое меню", "outline")}</div></section>`;
  }

  async function waitForMenu(job, pollSeq) {
    const deadline = Date.now() + 6 * 60 * 1000;
    let result = job;
    while (pollSeq === menuPollSeq && Date.now() < deadline) {
      if (result.status === "completed") return result;
      if (result.status === "failed") {
        throw Error(result.error || "Не удалось сформировать меню. Повторите запрос.");
      }
      await new Promise(resolve => setTimeout(resolve, 2000));
      if (pollSeq !== menuPollSeq) return null;
      result = await api(`/api/menu/${job.id}`);
    }
    if (pollSeq !== menuPollSeq) return null;
    throw Error("Генерация заняла слишком много времени. Повторите запрос немного позже.");
  }

  async function renderMenu() {
    const pollSeq = ++menuPollSeq;
    const config = await api("/api/menu");
    if (pollSeq !== menuPollSeq) return;
    const target = config.targets || {};
    const mealOptions = Object.entries(config.meals || {});
    root.innerHTML = `${head("Мой нутрициолог", "Личный чат о питании, продуктах и вашем дневнике.")}${tabs()}<section class="card stack"><div><h2>Генератор меню на день</h2><p class="muted">Укажите цели и выберите приёмы пищи. Nutrio составит меню из продуктов своего каталога и самостоятельно пересчитает КБЖУ.</p></div><form id="menu-form" class="stack"><div class="grid menu-targets">${[["kcal", "Калорийность, ккал"], ["protein", "Белки, г"], ["fat", "Жиры, г"], ["carbs", "Углеводы, г"]].map(([key, label]) => `<label>${label}<input type="number" name="${key}" min="1" max="10000" step="0.1" value="${target[key] ?? ""}" placeholder="${key === "kcal" ? "Например, 2000" : "Укажите цель"}" required></label>`).join("")}</div><fieldset class="stack"><legend>Приёмы пищи</legend><div class="menu-meal-options">${mealOptions.map(([key, label], index) => `<label class="checkline"><input type="checkbox" name="meals" value="${e(key)}" ${index < 4 ? "checked" : ""}><span>${e(label)}</span></label>`).join("")}</div><small class="muted">Выберите от двух до шести приёмов пищи.</small></fieldset><label>Пожелания к меню (необязательно)<textarea name="preferences" rows="3" maxlength="500" placeholder="Например: простые блюда, без рыбы, готовка до 30 минут"></textarea></label>${config.allergens?.length ? `<p class="warn">В профиле указаны аллергены: ${e(config.allergens.join(", "))}. Генератор постарается их исключить, но проверяйте состав продуктов самостоятельно.</p>` : ""}<div class="error" role="alert"></div><div class="actions">${submit("Сгенерировать меню")}</div><small class="muted">Генерация выполняется в фоне. Оставайтесь на этой вкладке — результат появится автоматически.</small></form></section><div id="menu-result-wrap"></div>`;
    bindTabs();
    formSubmit($("#menu-form"), async (values) => {
      const form = $("#menu-form");
      const selectedMeals = $$('input[name="meals"]:checked', form).map((el) => el.value);
      if (selectedMeals.length < 2 || selectedMeals.length > 6) throw Error("Выберите от двух до шести приёмов пищи.");
      const payload = {
        requestId: id(),
        targets: Object.fromEntries(["kcal", "protein", "fat", "carbs"].map((key) => [key, values[key]])),
        meals: selectedMeals,
        preferences: values.preferences,
      };
      const button = $("button[type=submit]", form);
      button.textContent = "Составляем меню…";
      try {
        const job = await api("/api/menu/generate", payload);
        const result = await waitForMenu(job, pollSeq);
        if (!form.isConnected || !result || pollSeq !== menuPollSeq) return;
        $("#menu-result-wrap").innerHTML = resultMarkup(result);
        bindResult(result);
      } finally {
        if (button.isConnected) button.textContent = "Сгенерировать меню";
      }
    });
  }

  function bindResult(result) {
    const sendDecision = async (action) => {
      const updated = await api(`/api/menu/${result.id}/feedback`, { action });
      $("#menu-result-wrap").innerHTML = resultMarkup(updated);
      bindResult(updated);
    };
    if ($("#menu-accept")) $("#menu-accept").onclick = () => sendDecision("accept");
    if ($("#menu-reject")) $("#menu-reject").onclick = () => sendDecision("reject");
    if ($("#menu-rating")) formSubmit($("#menu-rating"), async (d) => {
      const updated = await api(`/api/menu/${result.id}/feedback`, { action: "rate", rating: d.rating, comment: d.comment });
      $("#menu-result-wrap").innerHTML = resultMarkup(updated);
      bindResult(updated);
    });
    if ($("#menu-again")) $("#menu-again").onclick = () => renderMenu();
  }

  renderChat();
}
export async function notice() {
  if (
    !["dashboard", "diary", "foods"].includes(page) ||
    document.hidden ||
    $("dialog[open]")
  )
    return;
  const res = await api("/api/agent/notice", { surface: page });
  if (!res.notice) return;
  const n = res.notice,
    box = $("#notice");
  if (!box) return;
  box.innerHTML = `<div class="between"><div class="line">${face}<strong>Nutrio</strong></div><button class="iconbtn" data-act="dismiss" aria-label="Закрыть подсказку">${icon("close")}</button></div><p>${e(n.text)}</p><div class="actions"><button class="btn primary small" data-act="reply">Ответить</button><button class="btn outline small" data-act="later">Не сейчас</button><button class="textbtn" id="disable-notice">Отключить</button></div>`;
  box.hidden = false;
  $$("[data-act]", box).forEach(
    (b) =>
      (b.onclick = async () => {
        await api("/api/agent/notice", { action: b.dataset.act, id: n.id });
        box.hidden = true;
        if (b.dataset.act === "reply") location.assign("/assistant");
      }),
  );
  $("#disable-notice").onclick = async () => {
    const p = await api("/api/profile");
    await api("/api/profile", {
      ...p.answers,
      ...p.preferences,
      action: "preferences",
      enabled: false,
    });
    box.hidden = true;
    toast("Инициативные сообщения отключены");
  };
}
