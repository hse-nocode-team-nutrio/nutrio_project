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
  today,
  params,
  field,
} from "./ui.js";

export async function photo() {
  root.innerHTML = `${head("Фотоанализ", "Загрузите снимок блюда, проверьте состав и выберите порцию.")}<div class="split"><section class="card stack"><div class="drop" id="drop">${icon("upload")}<h2>Фотография блюда</h2><p class="pointer-tip">Перетащите фото или вставьте его из буфера (⌘V / Ctrl+V)</p><p class="touch-tip">Выберите изображение из галереи</p><small>JPEG, PNG, WebP · до 8 МБ</small><img id="preview" hidden alt="Предпросмотр выбранного блюда"></div><div class="actions">${btn("choose", "Загрузить фотографию", "outline", "upload")}${btn("remove-image", "Удалить", "ghost")}<input id="file" type="file" accept="image/jpeg,image/png,image/webp" hidden></div><div class="error" id="photo-error" role="alert"></div><div class="actions">${btn("analyze", "Проанализировать блюдо", "primary")}${link(entryPath("/calculator"), "Добавить вручную", "outline")}</div></section><aside class="card stack"><img class="cover" src="/static/nutrition/spring-plate.webp" alt="Образец снимка при дневном освещении"><h2>Как снять блюдо</h2><p>Поместите тарелку целиком в кадр. Снимайте сверху при ровном свете. Вес и состав после анализа можно уточнить вручную.</p></aside></div>`;
  if (document.body.dataset.preview === "true") {
    const aside = $("aside",root);
    aside.insertAdjacentHTML("beforeend", '<button class="btn outline" type="button" id="sample-analysis">Открыть пример разбора блюда</button><small>В локальном примере состав задан заранее. Можно заменить ингредиент, изменить вес и проверить нутриенты.</small>');
    $("#sample-analysis").onclick = async () => {
      const library = await api("/api/recipes");
      const sample = library.recipes.find(r => r.name === "Лосось с брокколи и киноа");
      if (!sample) return toast("Для примера нужен демонстрационный рецепт с лососем.");
      document.onpaste = null;
      await (await import("./kitchen.js")).calculator({photo:true, name:sample.name, portions:sample.portions,
        ingredients:sample.ingredients, cookedWeight:sample.cookedWeight});
    };
  }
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
  function renderChat() {
    root.innerHTML = `${head("Мой нутрициолог", "Личный чат о питании, продуктах и вашем дневнике.")}<div class="actions profile-tabs">${link("/menu", "Генерация меню", "soft", "bowl")}</div><div class="split"><section class="card stack"><div class="line">${face}<div><h2>Nutrio</h2><small class="muted">Помощник по питанию</small></div></div>${!data.messages.length ? "<p>Здравствуйте! О чём вы хотите поговорить?</p>" : ""}<div class="chat-log" id="messages" role="log" aria-label="Сообщения диалога">${data.messages.map((m) => `<div class="bubble ${m.role === "user" ? "user" : ""}">${e(m.body)}${sourceLinks(m.sources)}</div>`).join("")}</div><form class="stack">${field("date", "День дневника", day, "date", "required")}<label>Сообщение<textarea name="message" rows="3" maxlength="2400" required placeholder="Напишите Nutrio…"></textarea></label><small class="muted">Для личных вопросов Nutrio передаёт модели профиль и нужные записи дневника, а для составления меню — подходящие продукты каталога. Итоги КБЖУ рассчитывает приложение. Общие ответы проверяются по MedlinePlus, ВОЗ и NIH.</small>${errors}<div class="between">${submit("Отправить")}<span id="thinking" class="muted" hidden>Готовится ответ…</span></div></form></section><aside class="card stack"><h2>Начать разговор</h2><div class="chips">${questions.map((q, i) => `<button class="chip" data-question="${i}">${e(q)}</button>`).join("")}</div><hr class="divider"><h3>История диалогов</h3><div class="stack">${data.conversations.map((c) => `<button class="textbtn" data-conv="${c.id}">${e(c.title)}</button>`).join("") || '<p class="hint">Здесь появятся сохранённые диалоги.</p>'}</div><div class="actions">${btn("new-chat", "Новый диалог", "outline small")}${btn("clear-chat", "Удалить историю", "ghost small")}</div></aside></div>`;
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
