import { breakdown, collectMicros, definitions, fromRows, microFields } from "./micros.js";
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
  metrics,
  toast,
  modal,
  closeModal,
  icon,
  params,
  entryPath,
  today,
  fmt,
  keys,
  labels,
  meals,
  nutrients,
  id,
  same,
  opts,
  track,
} from "./ui.js";
import { portionForm } from "./journal.js";

function catalogMarkup() {
  return `<div class="stack"><div class="between"><h2>Ингредиенты</h2>${btn("custom", "По этикетке", "soft small", "plus")}</div><div id="pinned" class="stack" hidden></div>${field("query", "Найти продукт", "", "search", 'placeholder="Например, гречка" autocomplete="off"')}<div class="form-grid">${select("category", "Категория", [["", "Все категории"]], "")}${select(
    "filter",
    "Подборка",
    [
      ["", "Все продукты"],
      ["favorites", "Избранное"],
      ["recent", "Недавние"],
    ],
    "",
  )}</div><div class="catalog-list" id="catalog-results" aria-live="polite"></div><div class="between">${btn("prev-foods", "Назад", "outline small")}<small id="page-count"></small>${btn("next-foods", "Далее", "outline small")}</div></div>`;
}
async function activateCatalog(onPick, pinsReady = () => {}) {
  let pageNo = 1,
    seq = 0;
  const cat = $("[name=category]"),
    filter = $("[name=filter]"),
    query = $("[name=query]");
  async function load() {
    const n = ++seq,
      r = await api(
        "/api/foods?" +
          new URLSearchParams({
            category: cat.value,
            filter: filter.value,
            q: query.value,
            page: pageNo,
          }),
      );
    if (n !== seq) return;
    if (cat.options.length === 1)
      cat.insertAdjacentHTML("beforeend", opts(same(r.categories), ""));
    $("#catalog-results").innerHTML =
      r.foods
        .map(
          (f, i) =>
            `<div class="line list-item"><div><strong>${e(f.name)}</strong><small>${e(f.category)} · ${fmt(f.per100.kcal)} ккал / 100&nbsp;г</small><small>${f.private ? "Мой ингредиент" : `<a class="textbtn" href="${e(f.source)}" target="_blank" rel="noopener">USDA SR Legacy</a>`}${f.biotinSource ? ` · <a class="textbtn" href="${e(f.biotinSource)}" target="_blank" rel="noopener">B7: таблица MEXT</a>` : ""}</small>${breakdown(fromRows([{...f, grams:100}]), "Состав на 100 г")}</div>${favoriteButton(f.id, f.name, f.favorite)}<button type="button" class="iconbtn" data-add="${i}" aria-label="Добавить ${e(f.name)}">${icon("plus")}</button></div>`,
        )
        .join("") ||
      '<p class="empty">Продукт не найден. Можно добавить данные с упаковки.</p>';
    $("#prev-foods").disabled = r.page <= 1;
    $("#next-foods").disabled = r.page >= r.pages;
    $("#page-count").textContent =
      `${r.page} из ${r.pages} · продуктов: ${r.count}`;
    $$("[data-add]").forEach(
      (b) => (b.onclick = () => onPick(r.foods[+b.dataset.add])),
    );
  }
  const pins = await favoritesPicker($("#pinned"), onPick, load);
  pinsReady(pins);
  function update() {
    pageNo = 1;
    load().catch((ex) => toast(ex.message));
  }
  query.oninput = cat.onchange = filter.onchange = update;
  $("#prev-foods").onclick = () => {
    pageNo--;
    load();
  };
  $("#next-foods").onclick = () => {
    pageNo++;
    load();
  };
  $("#custom").onclick = () => {
    const m = modal(
      "Продукт с этикетки",
      `<form class="stack"><label>Прочитать фото этикетки<input type="file" name="labelPhoto" accept="image/jpeg,image/png,image/webp"></label><small role="status" id="label-status">Загрузите фото или введите значения на 100 г вручную.</small>${field("name", "Название", "", "text", 'required maxlength="120"')}${select(
        "category",
        "Категория",
        [...cat.options].slice(1).map((o) => [o.value, o.text]),
        "Другие продукты",
      )}<div class="form-grid">${keys.map((k, i) => field(k, labels[i] + (i ? ", г" : ", ккал"), "", "number", `required min="0" max="${i ? 100 : 1000}" step="0.01"`)).join("")}</div><details class="micro-details"><summary>Клетчатка и витамины на 100 г</summary><div class="form-grid">${microFields()}</div></details>${errors}${submit("Сохранить продукт")}</form>`,
    );
    const labelForm = $("form", m);
    const fileInput = $("[name=labelPhoto]", m);
    fileInput.onchange = async () => {
      const file = fileInput.files[0];
      if (!file) return;
      const status = $("#label-status", m);
      const fields = $$("input,select,button", labelForm);
      fields.forEach(el => { el.disabled = true; });
      try {
        if (file.size > 8 * 1024 * 1024) throw Error("Выберите фото до 8 МБ.");
        status.textContent = "Читаю этикетку…";
        const data = new FormData();
        data.append("image", file);
        const result = await api("/api/photo/label", data);
        for (const k of ["name", ...keys]) labelForm.elements[k].value = result[k] ?? "";
        for (const key of Object.keys(definitions)) labelForm.elements["nut_" + key].value = result.micros?.[key] ?? "";
        status.textContent = "Сверьте значения с упаковкой и заполните пропуски.";
      } catch (ex) { status.textContent = ex.message + " Доступен ручной ввод."; }
      finally { fields.forEach(el => { el.disabled = false; }); }
    };
    const requestId = id();
    formSubmit($("form", m), async (d) => {
      delete d.labelPhoto;
      d.micros = collectMicros(d);
      for (const key of Object.keys(definitions)) delete d["nut_" + key];
      const f = await api("/api/foods", { ...d, requestId });
      closeModal();
      cat.value = filter.value = "";
      query.value = f.name;
      await load();
      toast("Ингредиент сохранён в каталоге");
    });
  };
  await load();
}
function scaled(v, n) {
  return Object.fromEntries(keys.map((k) => [k, v[k] * n]));
}
function sum(rows) {
  return Object.fromEntries(
    keys.map((k) => [
      k,
      rows.reduce(
        (s, r) => s + ((r.per100?.[k] ?? 0) * (r.grams || 0)) / 100,
        0,
      ),
    ]),
  );
}
export async function calculator(initial = null) {
  const originPhoto = initial?.photo === true;
  let recipe =
    initial ||
    (params.get("recipe")
      ? await api("/api/recipes?id=" + encodeURIComponent(params.get("recipe")))
      : {});
  let rows = (recipe.ingredients || []).map((x) => ({ ...x })),
    replaceIndex = null,
    requestId = id();
  const duplicate = params.get("copy") === "1";
  let savedId = duplicate ? null : recipe.id,
    revision = recipe.revision;
  let savedClean = Boolean(savedId);
  root.innerHTML = `${head(originPhoto ? "Проверьте результат" : "Калькулятор КБЖУ", originPhoto ? "Пищевая ценность определена приблизительно. Проверьте ингредиенты и размер порции перед сохранением." : "Соберите блюдо из ингредиентов и запишите свою порцию.")}${originPhoto && initial.preview ? `<img class="cover" src="${e(initial.preview)}" alt="Загруженное блюдо">` : ""}<div class="two"><section class="card" id="catalog" tabindex="-1">${catalogMarkup()}</section><section class="card stack" id="composition" tabindex="-1"><div class="between"><h2>Состав блюда</h2><span class="tag" id="row-count"></span></div>${field("dish", "Название блюда", (duplicate ? "Копия · " : "") + (recipe.name || ""), "text", 'placeholder="Например, мой завтрак" maxlength="120"')}<div id="ingredients"></div><div class="form-grid">${field("portions", "Равных порций", recipe.portions || 1, "number", 'min="1" max="200" step="1"')}${field("cooked", "Вес готового блюда, г", recipe.cookedWeight ?? "", "number", 'min="0.01" max="100000" step="any" placeholder="Если взвесили"')}</div><div id="summary" aria-live="polite"></div>${errors}<div class="actions">${btn("save-recipe", "Сохранить блюдо", "primary", "check")}${btn("log-recipe", "Добавить в дневник", "outline", "diary")}</div><a class="textbtn" href="${e(entryPath("/foods?tab=recipes"))}">Открыть мои блюда</a></section></div>`;
  const section = $("#composition"),
    err = $(".error", section);
  function feedback(msg) {
    err.textContent = msg;
  }
  function values() {
    return {
      id: savedId || null,
      revision: revision || null,
      name: $("[name=dish]").value.trim(),
      portions: Number($("[name=portions]").value),
      cookedWeight: $("[name=cooked]").value || null,
      ingredients: rows,
    };
  }
  function dirty() {
    savedClean = false;
    requestId = id();
    feedback("");
  }
  function summarize() {
    $("#row-count").textContent = rows.length + " поз.";
    const data = values(),
      totals = sum(rows),
      grams = rows.reduce((n, r) => n + Number(r.grams || 0), 0);
    $("#summary").innerHTML =
      `<div class="stack"><h3>Итого · ингредиенты ${fmt(grams)} г</h3>${metrics(totals)}<p><b>На порцию</b><br>${data.portions > 0 ? nutrients(scaled(totals, 1 / data.portions)) : "Укажите количество порций"}</p>${breakdown(fromRows(rows),"Все нутриенты блюда")}${data.portions > 0 ? breakdown(fromRows(rows,1/data.portions),"Нутриенты на порцию") : ""}${data.cookedWeight > 0 ? `<p><b>На 100 г готового блюда</b><br>${nutrients(scaled(totals, 100 / data.cookedWeight))}</p>${breakdown(fromRows(rows,100/data.cookedWeight),"Нутриенты на 100 г готового блюда")}` : '<p class="hint">Для расчёта на 100 г укажите фактический вес после приготовления.</p>'}</div>`;
  }
  let favorites;
  function draw() {
    $("#ingredients").innerHTML =
      rows
        .map(
          (r, i) =>
            `<div class="ingredient stack"><div class="line"><div><strong>${e(r.name)}</strong></div>${r.foodId ? favoriteButton(r.foodId, r.name) : `<button type="button" class="iconbtn" data-pin-new="${i}" aria-label="Сохранить в избранное: ${e(r.name)}">${icon("heart")}</button>`}<button data-remove="${i}" class="iconbtn" aria-label="Удалить ингредиент ${e(r.name)}">${icon("close")}</button></div>${field("grams-" + i, "Вес, г", r.grams ?? "", "number", `data-grams="${i}" min="0.01" max="50000" step="any"`)}<small data-line="${i}"></small><div data-micro-line="${i}"></div><div class="actions"><button data-replace="${i}" class="textbtn">Заменить</button>${originPhoto || r.override ? `<button class="textbtn" data-adjust="${i}">Исправить КБЖУ</button>` : ""}</div></div>`,
        )
        .join("") ||
      '<p class="empty">Найдите продукт в каталоге и нажмите «Добавить».</p>';
    function line(i) {
      const r = rows[i];
      $(`[data-micro-line="${i}"]`).innerHTML = breakdown(fromRows([r]), "Нутриенты ингредиента");
      $("[data-line='" + i + "']").textContent =
        keys.every((k) => r.per100?.[k] != null) && r.grams
          ? nutrients(scaled(r.per100, r.grams / 100))
          : "Уточните вес и пищевую ценность";
    }
    rows.forEach((_, i) => line(i));
    favorites?.sync();
    $$("[data-pin-new]").forEach(b => b.onclick = async () => {
      const row = rows[Number(b.dataset.pinNew)];
      if (keys.some(k => row.per100?.[k] == null)) {
        feedback("Сначала укажите КБЖУ ингредиента.");
        return;
      }
      b.disabled = true;
      try {
        const f = await api("/api/foods", { action: "pinIngredient", name: row.name,
          ...Object.fromEntries(keys.map(k => [k, Number(row.per100[k].toFixed(2))])),
          category: "Другие продукты", requestId: id() });
        row.foodId = f.id;
        dirty();
        await favorites.refresh();
        draw();
      } catch (ex) { feedback(ex.message); }
      finally { b.disabled = false; }
    });
    $$("[data-grams]").forEach(
      (input) =>
        (input.oninput = () => {
          const i = +input.dataset.grams;
          rows[i].grams = input.value === "" ? null : Number(input.value);
          dirty();
          line(i);
          summarize();
        }),
    );
    $$("[data-remove]").forEach(
      (b) =>
        (b.onclick = () => {
          rows.splice(+b.dataset.remove, 1);
          replaceIndex = null;
          dirty();
          draw();
        }),
    );
    $$("[data-replace]").forEach(
      (b) =>
        (b.onclick = () => {
          replaceIndex = +b.dataset.replace;
          $("[name=query]").focus();
          toast("Выберите замену в каталоге");
        }),
    );
    $$("[data-adjust]").forEach(
      (b) =>
        (b.onclick = () => {
          const r = rows[+b.dataset.adjust],
            m = modal(
              "Исправить ингредиент",
              `<form class="stack">${field("name", "Название", r.name, "text", "required")}<p class="hint">Укажите значения на 100 г.</p>${keys.map((k, i) => field(k, labels[i], r.per100?.[k] ?? "", "number", `required min="0" max="${i ? 100 : 1000}" step="any"`)).join("")}${errors}${submit("Применить")}</form>`,
            );
          formSubmit($("form", m), async (d) => {
            r.name = d.name;
            r.per100 = Object.fromEntries(keys.map((k) => [k, Number(d[k])]));
            r.override = true;
            closeModal();
            dirty();
            draw();
          });
        }),
    );
    summarize();
  }
  function add(f) {
    const row = { foodId: f.id, name: f.name, grams: 100, per100: f.per100, micros: f.micros };
    if (replaceIndex !== null) {
      row.grams = rows[replaceIndex].grams;
      rows[replaceIndex] = row;
      replaceIndex = null;
    } else rows.push(row);
    dirty();
    draw();
    track("ingredient_added");
    toast("Добавлено: " + f.name);
  }
  function valid() {
    const d = values();
    if (!d.name || !rows.length)
      throw Error("Введите название блюда и добавьте хотя бы один ингредиент.");
    if (
      !Number.isInteger(d.portions) ||
      d.portions < 1 ||
      d.portions > 200 ||
      (d.cookedWeight !== null && Number(d.cookedWeight) <= 0)
    )
      throw Error("Проверьте число порций и вес готового блюда.");
    if (
      rows.some(
        (r) => !(r.grams > 0) || keys.some((k) => r.per100?.[k] == null),
      )
    )
      throw Error("Уточните вес и КБЖУ каждого ингредиента.");
    return d;
  }
  ["dish", "portions", "cooked"].forEach(
    (n) =>
      ($("[name=" + n + "]").oninput = () => {
        dirty();
        summarize();
      }),
  );
  $("#save-recipe").onclick = async (ev) => {
    const b = ev.currentTarget;
    b.disabled = true;
    try {
      const d = valid(),
        r = await api("/api/recipes", { ...d, requestId });
      savedClean = true;
      savedId = r.id;
      revision = r.revision;
      requestId = id();
      toast("Блюдо сохранено");
      b.textContent = "Сохранить изменения";
    } catch (ex) {
      feedback(ex.message);
      track("save_failed");
    } finally {
      b.disabled = false;
    }
  };
  $("#log-recipe").onclick = () => {
    try {
      const d = valid();
      track("food_log_started");
      portionForm(
        {
          name: d.name,
          weight: d.cookedWeight ? d.cookedWeight / d.portions : null,
          day: params.get("date") || today,
          meal: params.get("meal") || "lunch",
        },
        async (form) =>
          api("/api/diary", {
            ...d,
            ...form,
            recipeId: savedClean && !originPhoto ? savedId : null,
            recipeRevision: revision,
            method: originPhoto ? "photo" : "manual",
            weight: d.cookedWeight,
          }),
      );
    } catch (ex) {
      feedback(ex.message);
    }
  };
  draw();
  await activateCatalog(add, pins => { favorites = pins; pins.sync(); });
  if (!initial && params.get("food")) {
    const f = await api(
      "/api/foods?id=" + encodeURIComponent(params.get("food")),
    );
    add(f);
    $("[name=dish]").value = f.name;
  }
}
export async function foods() {
  const isRecipes = params.get("tab") === "recipes";
  root.innerHTML = `${head("Продукты и блюда", "Справочник ингредиентов, ваши этикетки и сохранённые рецепты.")}<div class="stack"><div class="tabs" aria-label="Разделы справочника"><a ${!isRecipes ? 'aria-current="page"' : ""} class="${isRecipes ? "" : "active"}" href="${e(entryPath("/foods"))}">Продукты</a><a ${isRecipes ? 'aria-current="page"' : ""} class="${isRecipes ? "active" : ""}" href="${e(entryPath("/foods?tab=recipes"))}">Мои блюда</a></div><section class="card" id="library"></section></div>`;
  if (!isRecipes) {
    $("#library").innerHTML = catalogMarkup();
    await activateCatalog((f) =>
      location.assign(entryPath("/calculator?food=" + f.id)),
    );
    return;
  }
  const { recipes } = await api("/api/recipes");
  $("#library").innerHTML =
    `<div class="between"><h2>Мои блюда</h2>${link(entryPath("/calculator"), "Создать блюдо", "primary", "plus")}</div>${recipes.map((r, i) => `<article class="list-item stack"><div class="between"><h3>${e(r.name)}</h3><button data-star="${i}" class="iconbtn" aria-label="Избранное: ${e(r.name)}" aria-pressed="${r.favorite}">${icon("heart")}</button></div><small>${e(r.ingredients.map((s) => s.name + " · " + fmt(s.grams) + " г").join(" / "))}</small><p>${nutrients(r.totals)}<br><small>${r.portions} порц. · ингредиенты ${fmt(r.ingredients.reduce((s, x) => s + x.grams, 0))} г · ${e(r.created)}</small></p>${breakdown(fromRows(r.ingredients,1/r.portions),"Нутриенты на порцию")}<div class="actions"><button class="btn primary small" data-log="${i}">В дневник</button>${link(entryPath("/calculator?recipe=" + r.id), "Редактировать", "outline small")}${link(entryPath("/calculator?recipe=" + r.id + "&copy=1"), "Дублировать", "soft small")}</div></article>`).join("") || '<p class="empty">Сохраните своё первое блюдо в калькуляторе, чтобы снова добавить его одним действием.</p>'}`;
  $$("[data-star]").forEach(
    (b) =>
      (b.onclick = async () => {
        const r = recipes[+b.dataset.star];
        await api("/api/recipes", {
          action: "favorite",
          id: r.id,
          revision: r.revision,
          value: !r.favorite,
          requestId: id(),
        });
        await foods();
      }),
  );
  $$("[data-log]").forEach(
    (b) =>
      (b.onclick = () => {
        const r = recipes[+b.dataset.log];
        track("food_log_started");
        portionForm(
          {
            name: r.name,
            day: params.get("date") || today,
            meal: params.get("meal") || "lunch",
            weight: r.cookedWeight ? r.cookedWeight / r.portions : null,
          },
          (d) =>
            api("/api/diary", {
              ...d,
              recipeId: r.id,
              recipeRevision: r.revision,
            }),
        );
      }),
  );
}
