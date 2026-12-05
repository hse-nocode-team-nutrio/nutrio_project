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
  toast,
  confirmAction,
  face,
  icon,
  fmt,
  keys,
  today,
  shift,
  entryPath,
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
  "Что приготовить сегодня на ужин?",
  "Как сделать питание разнообразнее?",
  "Объясни мои показатели КБЖУ",
  "Проанализируй мой дневник питания за сегодня",
];
export async function chat(requested = null, fresh = false) {
  const data = await api(
    "/api/assistant/chat" + (requested ? "?id=" + requested : ""),
  );
  if (fresh) {
    data.id = null;
    data.messages = [];
  }
  root.innerHTML = `${head("Мой нутрициолог", "Личный чат о питании, продуктах и вашем дневнике.")}<p class="development-note">ИИ-нутрициолог в разработке</p><div class="split"><section class="card stack"><div class="line">${face}<div><h2>Nutrio</h2><small class="muted">Помощник по питанию</small></div></div>${!data.messages.length ? "<p>Здравствуйте! О чём вы хотите поговорить?</p>" : ""}<div class="chat-log" id="messages" role="log" aria-label="Сообщения диалога">${data.messages.map((m) => `<div class="bubble ${m.role === "user" ? "user" : ""}">${e(m.body)}${m.sources?.length ? `<small><br>Источники: ${e(m.sources.map((s) => s.id + " · " + s.version).join(", "))}</small>` : ""}</div>`).join("")}</div><form class="stack"><label>Сообщение<textarea name="message" rows="3" maxlength="2400" required placeholder="Напишите Nutrio…"></textarea></label><small class="muted">При отправке настроенная модель получает вопрос, пищевые ограничения и соответствующую часть профиля.</small>${errors}<div class="between">${submit("Отправить")}<span id="thinking" class="muted" hidden>Готовится ответ…</span></div></form></section><aside class="card stack"><h2>Начать разговор</h2><div class="chips">${questions.map((q, i) => `<button class="chip" data-question="${i}">${e(q)}</button>`).join("")}</div><hr class="divider"><h3>История диалогов</h3><div class="stack">${data.conversations.map((c) => `<button class="textbtn" data-conv="${c.id}">${e(c.title)}</button>`).join("") || '<p class="hint">Здесь появятся сохранённые диалоги.</p>'}</div><div class="actions">${btn("new-chat", "Новый диалог", "outline small")}${btn("clear-chat", "Удалить историю", "ghost small")}</div></aside></div>`;
  const input = $("[name=message]");
  $$("[data-question]").forEach(
    (b) =>
      (b.onclick = () => {
        input.value = questions[+b.dataset.question];
        input.focus();
      }),
  );
  $$("[data-conv]").forEach((b) => (b.onclick = () => chat(b.dataset.conv)));
  $("#new-chat").onclick = () => chat(null, true);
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
      });
      await chat(r.id);
    } finally {
      const t = $("#thinking");
      if (t) t.hidden = true;
    }
  });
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
const titles = {
  users: "Пользователи к концу периода",
  registered: "Регистрации когорты",
  onboarded: "Завершили анкету",
  firstLog: "Сделали первую запись",
  returned: "Вернулись в другой день",
  registrationConversion: "Регистрация → анкета, %",
  logConversion: "Анкета → запись, %",
  returnConversion: "Запись → возврат, %",
  recipeAuthors: "Авторы рецептов",
  recipes: "Созданные блюда",
  logs: "Сохранения в дневник",
  photos: "Запросы фотоанализа",
  photoErrorRate: "Ошибки фотоанализа, %",
  chats: "Обращения в чат",
  popupClicks: "Ответы на подсказки",
  popupRate: "Ответы / показы, %",
  disabled: "Отключения помощника",
};
export async function analytics() {
  root.innerHTML = `${head("Продуктовая аналитика", "Воронка уникальных пользователей и события выбранного периода.")}<form class="card stack"><div class="form-grid">${field("start", "С", shift(today, -29), "date", "required")}${field("end", "По", today, "date", "required")}${select(
    "test",
    "Набор данных",
    [
      [0, "Фактические"],
      [1, "Учебные"],
    ],
    0,
  )}</div>${errors}${submit("Применить фильтр")}</form><div class="stack" id="report" style="margin-top:18px"></div>`;
  async function load(d) {
    const { metrics: m } = await api(
      "/api/analytics?" + new URLSearchParams(d),
    );
    $("#report").innerHTML =
      `<section class="card stack"><h2>Воронка</h2>${["registered", "onboarded", "firstLog", "returned"].map((k) => `<div><div class="between"><span>${titles[k]}</span><b>${m[k]}</b></div><progress aria-label="${e(titles[k])}" value="${m[k]}" max="${m.registered || 1}"></progress></div>`).join("")}</section><section class="card stack"><h2>Показатели</h2><div class="metric-grid">${Object.entries(
        titles,
      )
        .map(
          ([k, l]) =>
            `<div class="metric"><small>${l}</small><b>${fmt(m[k])}</b></div>`,
        )
        .join(
          "",
        )}</div></section><details class="card"><summary>Исходные счётчики событий</summary>${
        Object.entries(m.events)
          .map(([k, v]) => `<p>${e(k)} · ${v}</p>`)
          .join("") || "За период нет событий"
      }</details>`;
  }
  const f = $("form", root);
  formSubmit(f, load);
  await load(Object.fromEntries(new FormData(f)));
}
