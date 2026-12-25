// Быстрое добавление продукта в дневник: найти продукт, ввести граммы, нажать «Добавить».
// Несколько продуктов добавляются по очереди, окно не закрывается после каждого.
import {
  $,
  $$,
  e,
  api,
  modal,
  closeModal,
  field,
  select,
  errors,
  fmt,
  keys,
  labels,
  nutrients,
  toast,
  track,
  id,
  meals,
  today,
} from "./ui.js";

import { breakdown, fromRows, microFields, collectMicros } from "./micros.js";

const MAX_GRAMS = 5000;

export function sourceName(url) {
  try {
    const host = new URL(url).hostname.replace(/^www\./, "");
    return host.includes("usda.gov") ? "USDA SR Legacy" : host;
  } catch {
    return "Источник";
  }
}

export function totalsFor(per100, grams) {
  return Object.fromEntries(keys.map((k) => [k, (per100[k] * grams) / 100]));
}

// Проверка веса. Возвращает текст ошибки или пустую строку.
export function gramsProblem(value) {
  if (value === "" || value == null) return "Введите, сколько граммов вы съели.";
  const g = Number(value);
  if (!Number.isFinite(g) || g <= 0) return "Вес должен быть больше 0 г.";
  if (g < 1) return "Укажите вес от 1 г.";
  if (g > MAX_GRAMS) return `Слишком большой вес. Укажите до ${MAX_GRAMS} г за один раз.`;
  return "";
}

// У готовых блюд из справочника КБЖУ средние: у конкретного блюда может быть иначе.
export function averageNote(food) {
  return food && !food.private && food.category === "Готовые блюда"
    ? "Средние значения по справочнику, у вашего блюда КБЖУ может немного отличаться."
    : "";
}

// Поля «Свой продукт»: название и КБЖУ на 100 г с упаковки.
export function ownFields(name = "") {
  return `${field("ownName", "Название", name, "text", 'maxlength="120" placeholder="Например, паста альфредо из магазина"')}
    <small class="muted">Значения на 100 г, как на упаковке.</small>
    <div class="form-grid">${keys.map((k, i) => field("own-" + k, labels[i] + (i ? ", г" : ", ккал"), "", "number", `min="0" max="${i ? 100 : 1000}" step="any" inputmode="decimal"`)).join("")}</div><details><summary>Клетчатка и витамины на 100 г</summary><div class="form-grid">${microFields()}</div></details>`;
}

// Проверяет поля «Свой продукт» и сохраняет продукт в «Мои продукты». Возвращает продукт.
export async function saveOwn(box, requestId) {
  const name = $("[name=ownName]", box).value.trim();
  if (!name) throw Error("Введите название продукта.");
  const values = {};
  for (const [i, k] of keys.entries()) {
    const raw = $("[name=own-" + k + "]", box).value;
    const v = Number(raw);
    if (raw === "" || !Number.isFinite(v) || v < 0 || v > (i ? 100 : 1000))
      throw Error(`Проверьте поле «${labels[i]}»: нужно число на 100 г.`);
    values[k] = v;
  }
  const micros = collectMicros(Object.fromEntries($$("input", box).map(input => [input.name, input.value])));
  return api("/api/foods", { name, ...values, micros, category: "Другие продукты", requestId });
}

// Маленькое окно «сколько граммов» для калькулятора: вес, КБЖУ сразу, «Добавить в блюдо».
export function gramsPrompt(food, onAdd, { start = "", button = "Добавить в блюдо" } = {}) {
  const note = averageNote(food);
  const m = modal(
    "Сколько граммов?",
    `<form class="stack" autocomplete="off"><div><strong>${e(food.name)}</strong><small class="muted">${e(food.category)} · ${fmt(food.per100.kcal, 0)} ккал / 100 г${food.private ? " · мой продукт" : " · источник: " + e(sourceName(food.source))}</small></div>
      ${note ? `<small class="muted">${e(note)}</small>` : ""}
      ${field("grams", "Вес в блюде, г", start, "number", 'inputmode="decimal" min="1" max="' + MAX_GRAMS + '" step="any" placeholder="например, 150"')}
      <p class="quick-kbju" aria-live="polite"></p>${errors}
      <div class="actions"><button type="submit" class="btn primary">${e(button)}</button></div></form>`,
  );
  const form = $("form", m),
    grams = $("[name=grams]", m),
    kbju = $(".quick-kbju", m),
    err = $(".error", m);
  grams.oninput = () => {
    const problem = gramsProblem(grams.value);
    kbju.textContent = problem && grams.value === "" ? "" : problem || "≈ " + nutrients(totalsFor(food.per100, Number(grams.value)));
  };
  grams.oninput();
  form.onsubmit = (ev) => {
    ev.preventDefault();
    const problem = gramsProblem(grams.value);
    if (problem) {
      err.textContent = problem;
      return grams.focus();
    }
    closeModal();
    onAdd(food, Number(grams.value));
  };
  grams.focus();
  return m;
}

export function quickAdd({ day = today, meal = "lunch", mealLabel, allergens = [], onSaved }) {
  const choices = { ...meals };
  if (mealLabel && !choices[meal]) choices[meal] = mealLabel;
  const selected = choices[meal] ? meal : Object.keys(choices)[0];
  const risky = new Set(allergens.map((a) => a.toLowerCase().replace("ё", "е")));
  const m = modal(
    "Добавить продукт",
    `<form class="stack" id="quick-form" autocomplete="off">
      <label>Продукт или блюдо<input type="search" name="q" placeholder="Например: борщ, гречка, кола" maxlength="120" aria-controls="quick-results"></label>
      <div id="quick-results" class="stack quick-results" aria-live="polite"></div>
      <button type="button" class="textbtn" id="quick-own-open">Нет в списке? Добавить свой продукт</button>
      <div id="quick-own" class="stack card" hidden>
        <strong>Свой продукт</strong>
        ${ownFields()}
        <div class="actions"><button type="button" class="btn soft" id="quick-own-save">Сохранить и выбрать</button><button type="button" class="textbtn" id="quick-own-cancel">Отмена</button></div>
        <p class="warn" id="quick-own-error" role="alert"></p>
      </div>
      <div id="quick-picked" class="stack quick-picked" hidden>
        <div class="between"><div><strong id="quick-name"></strong><small id="quick-meta" class="muted"></small></div><button type="button" class="textbtn" id="quick-change">Другой продукт</button></div>
        <p id="quick-allergen" class="warn" hidden></p>
        ${field("grams", "Сколько граммов", "", "number", 'inputmode="decimal" min="1" max="' + MAX_GRAMS + '" step="any" placeholder="например, 250"')}
        <small class="muted">Для напитков 1 мл примерно равен 1 г.</small>
        <p id="quick-kbju" class="quick-kbju" aria-live="polite"></p><div id="quick-micros"></div>
      </div>
      <div class="form-grid">${field("day", "Дата", day, "date", "required")}${select("meal", "Приём пищи", Object.entries(choices), selected)}</div>
      ${errors}
      <div class="actions"><button type="submit" class="btn primary">Добавить</button><button type="button" class="btn outline" id="quick-done">Готово</button></div>
      <div id="quick-added" class="stack" aria-live="polite"></div>
    </form>`,
  );
  const form = $("#quick-form", m),
    q = $("[name=q]", m),
    grams = $("[name=grams]", m),
    results = $("#quick-results", m),
    pickedBox = $("#quick-picked", m),
    kbju = $("#quick-kbju", m),
    err = $(".error", form),
    added = $("#quick-added", m);
  let found = [],
    picked = null,
    timer = null,
    asked = 0,
    busy = false;

  function showResults(list, emptyText) {
    found = list.slice(0, 8);
    results.innerHTML = found.length
      ? found
          .map(
            (f, i) =>
              `<button type="button" class="quick-item" data-pick="${i}"><strong>${e(f.name)}</strong><small>${e(f.category)} · ${fmt(f.per100.kcal, 0)} ккал / 100 г</small></button>`,
          )
          .join("")
      : `<p class="hint">${e(emptyText)}</p>`;
    $$("[data-pick]", results).forEach((b) => (b.onclick = () => pick(found[Number(b.dataset.pick)])));
  }

  async function load() {
    const text = q.value.trim();
    const ticket = ++asked;
    try {
      if (text) {
        const r = await api("/api/foods?" + new URLSearchParams({ q: text }));
        if (ticket !== asked) return;
        showResults(r.foods, "Ничего не нашлось. Попробуйте другое слово, например «суп» или «сок».");
      } else {
        const recent = await api("/api/foods?filter=recent");
        const list = recent.foods.length ? recent.foods : (await api("/api/foods?filter=favorites")).foods;
        if (ticket !== asked) return;
        showResults(list, "Начните вводить название продукта.");
        if (list.length) results.insertAdjacentHTML("afterbegin", '<small class="muted">Недавние и избранные</small>');
      }
    } catch (ex) {
      if (ticket === asked) results.innerHTML = `<p class="error">${e(ex.message)}</p>`;
    }
  }

  function updateKbju() {
    if (!picked) return;
    const problem = gramsProblem(grams.value);
    kbju.textContent = problem || "≈ " + nutrients(totalsFor(picked.per100, Number(grams.value)));
    $("#quick-micros", m).innerHTML = problem ? "" : breakdown(fromRows([{...picked, grams:Number(grams.value)}]), "Нутриенты порции");
    kbju.classList.toggle("warn", Boolean(problem) && grams.value !== "");
  }

  function pick(food) {
    picked = food;
    results.hidden = true;
    pickedBox.hidden = false;
    $("#quick-name", m).textContent = food.name;
    $("#quick-meta", m).textContent =
      `${food.category} · ${fmt(food.per100.kcal, 0)} ккал / 100 г · ${food.private ? "мой продукт" : "источник: " + sourceName(food.source)}` +
      (averageNote(food) ? ". " + averageNote(food) : "");
    ownBox.hidden = true;
    ownOpen.hidden = true;
    const warn = (food.allergens || []).filter((a) => risky.has(a.toLowerCase().replace("ё", "е")));
    const note = $("#quick-allergen", m);
    note.hidden = !warn.length;
    note.textContent = warn.length ? "Может содержать аллерген из вашей анкеты: " + warn.join(", ") : "";
    grams.value = "";
    updateKbju();
    err.textContent = "";
    grams.focus();
  }

  function reset() {
    picked = null;
    pickedBox.hidden = true;
    results.hidden = false;
    ownOpen.hidden = false;
    q.value = "";
    grams.value = "";
    q.focus();
    load();
  }

  const ownBox = $("#quick-own", m),
    ownOpen = $("#quick-own-open", m),
    ownErr = $("#quick-own-error", m);
  let ownRequest = id();
  ownOpen.onclick = () => {
    ownBox.hidden = false;
    ownOpen.hidden = true;
    $("[name=ownName]", ownBox).value = q.value.trim();
    $("[name=ownName]", ownBox).focus();
  };
  $("#quick-own-cancel", m).onclick = () => {
    ownBox.hidden = true;
    ownOpen.hidden = false;
    ownErr.textContent = "";
  };
  $("#quick-own-save", m).onclick = async (ev) => {
    const b = ev.currentTarget;
    ownErr.textContent = "";
    b.disabled = true;
    try {
      const food = await saveOwn(ownBox, ownRequest);
      ownRequest = id();
      $$("input", ownBox).forEach((el) => (el.value = ""));
      toast("Продукт сохранён: " + food.name);
      pick(food);
    } catch (ex) {
      ownErr.textContent = ex.message;
    } finally {
      b.disabled = false;
    }
  };

  q.oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(load, 250);
  };
  grams.oninput = updateKbju;
  $("#quick-change", m).onclick = reset;
  $("#quick-done", m).onclick = closeModal;

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (busy) return;
    err.textContent = "";
    // Enter в полях «Свой продукт» сохраняет продукт, а не запись.
    if (!ownBox.hidden && ownBox.contains(document.activeElement)) return $("#quick-own-save", m).click();
    if (!picked) {
      // Enter в строке поиска выбирает первый найденный продукт.
      if (found.length && q.value.trim()) return pick(found[0]);
      err.textContent = "Сначала выберите продукт из списка.";
      return q.focus();
    }
    const problem = gramsProblem(grams.value);
    if (problem) {
      err.textContent = problem;
      return grams.focus();
    }
    const d = Object.fromEntries(new FormData(form));
    busy = true;
    form.setAttribute("aria-busy", "true");
    try {
      const g = Number(grams.value);
      const result = await api("/api/diary", {
        action: "add",
        method: "product",
        ingredients: [{ foodId: picked.id, grams: g }],
        day: d.day,
        meal: d.meal,
        amount: 1,
        requestId: id(),
      });
      added.insertAdjacentHTML(
        "afterbegin",
        `<div class="list-item"><strong>✓ ${e(picked.name)}, ${fmt(g)} г</strong><small>${nutrients(result.log.totals)}</small></div>`,
      );
      toast(
        result.warnings?.length
          ? "Добавлено. Возможный аллерген: " + result.warnings.join(", ")
          : "Добавлено: " + picked.name,
      );
      reset();
      if (onSaved) onSaved(result);
    } catch (ex) {
      err.textContent = ex.message;
    } finally {
      busy = false;
      form.removeAttribute("aria-busy");
    }
  });

  load();
  q.focus();
  track("food_log_started");
  return m;
}
