export const $ = (s, root = document) => root.querySelector(s);
export const $$ = (s, root = document) => [...root.querySelectorAll(s)];
export const root = $("#content");
export const page = document.body.dataset.page;
export const today = document.body.dataset.today;
export const params = new URLSearchParams(location.search);
export const keys = ["kcal", "protein", "fat", "carbs"];
export const labels = ["Энергия", "Белки", "Жиры", "Углеводы"];
export const meals = {
  breakfast: "Завтрак",
  lunch: "Обед",
  dinner: "Ужин",
  snack: "Перекус",
};
export const e = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
export const icon = (n) =>
  `<svg class="icon" aria-hidden="true"><use href="/static/studio/icons.svg#${e(n)}"></use></svg>`;
export const face =
  '<img class="nutri-face" src="/static/studio/nutri-avatar.svg" alt="">';
export const fmt = (v, d = 1) =>
  v == null
    ? "—"
    : Number(v).toLocaleString("ru-RU", { maximumFractionDigits: d });
export const ds = (day, options = { day: "numeric", month: "long" }) =>
  new Date(day + "T12:00:00").toLocaleDateString("ru-RU", options);
export function shift(day, n) {
  const d = new Date(day + "T12:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
export const link = (path, text, style = "soft", i = "") =>
  `<a class="btn ${style}" href="${e(path)}">${i ? icon(i) : ""}${e(text)}</a>`;
export const btn = (id, text, style = "outline", i = "") =>
  `<button type="button" class="btn ${style}" id="${id}">${i ? icon(i) : ""}${e(text)}</button>`;
export const head = (title, desc = "", mark = "") =>
  `<header class="pagehead">${mark ? `<div class="eyebrow"><i></i>${e(mark)}</div>` : ""}<h1>${e(title)}</h1>${desc ? `<p>${e(desc)}</p>` : ""}</header>`;
export function entryPath(path) {
  const url = new URL(path, location.origin);
  for (const key of ["date", "meal"]) {
    if (params.has(key)) url.searchParams.set(key, params.get(key));
  }
  return url.pathname + url.search;
}
export const field = (name, label, value = "", type = "text", attrs = "") =>
  `<label>${e(label)}<input type="${type}" name="${name}" value="${e(value)}" ${attrs}></label>`;
export const opts = (pairs, selected) =>
  pairs
    .map(
      ([v, l]) =>
        `<option value="${e(v)}" ${String(v) === String(selected) ? "selected" : ""}>${e(l)}</option>`,
    )
    .join("");
export const select = (name, label, pairs, val) =>
  `<label>${e(label)}<select name="${name}">${opts(pairs, val)}</select></label>`;
export const submit = (t) =>
  `<button type="submit" class="btn primary">${e(t)}</button>`;
export const errors = '<div class="error" role="alert"></div>';
export const id = () => crypto.randomUUID();
export function toast(text) {
  const el = $("#toast");
  el.textContent = text;
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (el.hidden = true), 4200);
}
export async function api(path, data, method) {
  const opt = {
    method: method || (data === undefined ? "GET" : "POST"),
    headers: {},
  };
  if (opt.method !== "GET") {
    opt.headers["X-CSRFToken"] =
      document.cookie
        .split("; ")
        .find((s) => s.startsWith("csrftoken="))
        ?.slice(10) || $("input[name=csrfmiddlewaretoken]").value;
    if (data instanceof FormData) opt.body = data;
    else {
      opt.headers["Content-Type"] = "application/json";
      opt.body = JSON.stringify(data);
    }
  }
  let response;
  try {
    response = await fetch(path, opt);
  } catch {
    throw Error("Нет связи с сервером. Ваш ввод сохранён в открытой форме.");
  }
  const result = await response.json().catch(() => ({
    error: "Сервер не принял запрос. Обновите сессию и повторите.",
  }));
  if (!response.ok) {
    if (response.status === 401)
      toast("Сессия завершилась. Войдите в другой вкладке и повторите.");
    throw Error(result.error || "Не удалось выполнить запрос.");
  }
  return result;
}
export function track(kind) {
  api("/api/events", { kind }).catch(() => {});
}
export function formSubmit(form, handler) {
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (form.dataset.busy) return;
    form.dataset.busy = "1";
    form.setAttribute("aria-busy", "true");
    const b = ev.submitter || $("button[type=submit]", form),
      err = $(".error", form);
    if (err) err.textContent = "";
    if (b) b.disabled = true;
    try {
      await handler(Object.fromEntries(new FormData(form)), ev);
    } catch (ex) {
      if (err) err.textContent = ex.message;
      else toast(ex.message);
      if (!["login", "register", "forgot", "reset"].includes(page))
        track("save_failed");
    } finally {
      delete form.dataset.busy;
      form.removeAttribute("aria-busy");
      if (b) b.disabled = false;
    }
  });
}
export function modal(title, html) {
  const d = $("#dialog");
  if (d.open) d.close();
  d.innerHTML = `<div class="between"><h2 id="dialog-title">${e(title)}</h2><button class="iconbtn" type="button" aria-label="Закрыть">${icon("close")}</button></div><div class="stack" style="margin-top:18px">${html}</div>`;
  $(".iconbtn", d).onclick = () => d.close();
  d.showModal();
  return d;
}
export const closeModal = () => $("#dialog").close();
export function confirmAction(title, text, action) {
  const d = modal(
    title,
    `<form class="stack"><p>${e(text)}</p>${errors}<div class="actions">${btn("cancel", "Отмена")}${submit("Подтвердить")}</div></form>`,
  );
  $("#cancel", d).onclick = closeModal;
  formSubmit($("form", d), async () => {
    await action();
    closeModal();
  });
}
export function nutrients(v) {
  return keys
    .map(
      (k, i) =>
        `${["", "Б ", "Ж ", "У "][i]}${fmt(v?.[k])}${i ? " г" : " ккал"}`,
    )
    .join(" · ");
}
export const metrics = (v) =>
  `<div class="metric-grid">${keys.map((k, i) => `<div class="metric"><small>${labels[i]}, ${i ? "г" : "ккал"}</small><b>${fmt(v?.[k])}</b></div>`).join("")}</div>`;
export function failure(err) {
  root.innerHTML = `<section class="card stack"><h2>Не удалось открыть страницу</h2><p class="error">${e(err.message)}</p>${btn("retry", "Попробовать снова")}</section>`;
  $("#retry").onclick = () => location.reload();
}
export function addMenu() {
  modal(
    "Добавить еду",
    `<div class="stack">${link(entryPath("/calculator"), "Добавить ингредиенты вручную", "primary", "calculator")} ${link(entryPath("/foods?tab=recipes"), "Выбрать сохранённое блюдо", "outline", "foods")} ${link(entryPath("/photo-analysis"), "Проанализировать фотографию", "outline", "camera")}</div>`,
  );
}
export const activityLabels = [
  "Преимущественно сидячий образ жизни",
  "Низкая активность",
  "Умеренная активность",
  "Высокая активность",
  "Очень высокая активность",
];
export const goalLabels = {
  healthy: "Здоровое питание",
  lose: "Снижение веса",
  gain: "Набор веса",
};
export const diets = [
  "Без специальных ограничений",
  "Вегетарианское",
  "Веганское",
  "Пескетарианское",
  "Другое",
];
export const allergens = [
  "Молоко",
  "Яйца",
  "Арахис",
  "Орехи",
  "Рыба",
  "Ракообразные",
  "Моллюски",
  "Пшеница",
  "Соя",
  "Кунжут",
];
export const same = (v) => v.map((x) => [x, x]);
export function check(name, label, on = false) {
  return `<label class="check"><input type="checkbox" name="${name}" ${on ? "checked" : ""}>${e(label)}</label>`;
}
export function cycleFields(a) {
  return `<div class="stack">${check("cycleEnabled", "Учитывать менструальный цикл", a.cycleEnabled)}<div class="form-grid" data-cycle ${a.cycleEnabled ? "" : "hidden"}>${field("cycleStart", "Начало последней менструации", a.cycleStart, "date", `max="${today}"`)}${field("cycleLength", "Средняя длина цикла, дней", a.cycleLength, "number", 'min="10" max="100"')}</div><small class="muted">Добровольно. При отключении даты удаляются. Ориентир калорий сохраняется.</small></div>`;
}
export function bindCycle(container) {
  const toggle = $("[name=cycleEnabled]", container);
  if (toggle)
    toggle.onchange = () => {
      $("[data-cycle]", container).hidden = !toggle.checked;
    };
}
export function goalsFields(targets) {
  return `<div class="form-grid">${keys.map((k, i) => field(k, labels[i] + (i ? ", г" : ", ккал"), targets?.[k] ?? "", "number", 'min="1" step="any"')).join("")}</div>`;
}
export const goalValues = (d) =>
  Object.fromEntries(keys.map((k) => [k, d[k] ?? ""]));
export const allLinks = [
  ["dashboard", "dashboard", "Обзор дня"],
  ["diary", "diary", "Дневник питания"],
  ["calculator", "calculator", "Калькулятор КБЖУ"],
  ["photo-analysis", "camera", "Фотоанализ"],
  ["foods", "foods", "Продукты и блюда"],
  ["assistant", "chat", "ИИ-нутрициолог"],
  ["profile", "profile", "Профиль"],
  ["settings", "settings", "Настройки"],
];

export function navigation() {
  const side = $("#sidenav");
  if (!side) return;
  const currentPath = page === "analytics" ? "admin/analytics" : page;
  const links = side.dataset.analytics
    ? [...allLinks, ["admin/analytics", "dashboard", "Аналитика"]]
    : allLinks;
  side.innerHTML = links.map(([path, symbol, label]) =>
    `<a class="navlink ${currentPath === path ? "active" : ""}" ${currentPath === path ? 'aria-current="page"' : ""} href="/${path}">${icon(symbol)}${label}</a>`
  ).join("");
  $("#bottomnav").innerHTML = [
    ["dashboard", "dashboard", "Главная"],
    ["diary", "diary", "Дневник"],
    ["add", "plus", "Добавить"],
    ["assistant", "chat", "Nutrio"],
    ["profile", "profile", "Профиль"],
  ]
    .map(([path, i, label]) =>
      path === "add"
        ? `<button type="button" id="open-add">${icon(i)}${label}</button>`
        : `<a class="${path === page ? "active" : ""}" ${path === page ? 'aria-current="page"' : ""} href="/${path}">${icon(i)}${label}</a>`,
    )
    .join("");
  $("#open-add").onclick = addMenu;
}
