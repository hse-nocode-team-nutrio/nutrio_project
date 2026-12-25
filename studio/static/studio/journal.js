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
  entryPath,
  link,
  formSubmit,
  select,
  toast,
  track,
  confirmAction,
  modal,
  closeModal,
  face,
  icon,
  params,
  today,
  ds,
  shift,
  fmt,
  keys,
  labels,
  goalLabels,
  meals,
  nutrients,
  id,
} from "./ui.js";
import { quickAdd } from "./quickadd.js";

// Окно записи блюда в дневник. Если вес блюда известен, спрашиваем один раз:
// сколько граммов человек съел. Порции не спрашиваем, чтобы не вводить их дважды.
// weight — вес одной единицы записи в граммах (обычно всё блюдо целиком),
// reference — КБЖУ этой единицы, чтобы сразу показать, сколько выйдет.
export function portionForm(
  { name, weight, amount = 1, day = today, meal = "lunch", mealLabel, method = "add", reference = null, unitLabel = "Всё блюдо" },
  save,
) {
  const choices = { ...meals };
  if (mealLabel && !choices[meal]) choices[meal] = mealLabel;
  const selected = choices[meal] ? meal : Object.keys(choices)[0];
  const byGrams = Number(weight) > 0;
  const m = modal(
    method === "copy"
      ? "Копировать запись"
      : method === "edit"
        ? "Изменить запись"
        : "Добавить в дневник",
    `<form class="stack"><h3>${e(name)}</h3>${
      byGrams
        ? field("grams", "Сколько вы съели, г", Number((amount * weight).toFixed(1)), "number", 'required min="0.1" max="100000" step="any" inputmode="decimal"') +
          `<small class="muted">${method === "add" ? `${e(unitLabel)} — ${fmt(weight)} г. Если съели часть, впишите свой вес.` : `Сейчас записано ${fmt(amount * weight)} г. Впишите, сколько вы съели на самом деле.`}</small>`
        : field("amount", "Сколько порций вы съели", amount, "number", 'required min="0.001" max="10000" step="any" inputmode="decimal"') +
          '<small class="muted">Вес блюда не указан, поэтому запись по порциям: 1 — одна порция, 0.5 — половина.</small>'
    }<p class="quick-kbju" id="portion-kbju" aria-live="polite"></p>${field("day", "Дата", day, "date", "required")}${select("meal", "Приём пищи", Object.entries(choices), selected)}${errors}${submit("Сохранить запись")}</form>`,
  );
  const input = $(byGrams ? "[name=grams]" : "[name=amount]", m);
  const share = () => Number(input.value) / (byGrams ? weight : 1);
  const preview = () => {
    const box = $("#portion-kbju", m);
    if (!reference || !(share() > 0)) return (box.textContent = "");
    box.textContent = "≈ " + nutrients(Object.fromEntries(keys.map((k) => [k, (reference[k] || 0) * share()])));
  };
  input.oninput = preview;
  preview();
  const requestId = id();
  formSubmit($("form", m), async (d) => {
    delete d.grams;
    const result = await save({ ...d, amount: share(), requestId });
    closeModal();
    toast(
      result?.warnings?.length
        ? "Запись сохранена. Возможный аллерген: " + result.warnings.join(", ")
        : "Запись сохранена",
    );
    return result;
  });
}
function balance(d, goal) {
  const energy = d.totals.kcal,
    target = d.targets.kcal,
    left = target ? target - energy : null;
  const plan = target
    ? `<div class="plan-fact" role="group" aria-label="План и факт за день"><p><small>План</small><b>${fmt(target, 0)} ккал</b></p><p><small>Съедено</small><b>${fmt(energy, 0)} ккал</b></p><p><small>${left >= 0 ? "Осталось" : "Сверх плана"}</small><b class="${left >= 0 ? "" : "over"}">${fmt(Math.abs(left), 0)} ккал</b></p></div>`
    : "";
  const source =
    d.targetsSource === "estimate"
      ? '<p class="hint">Норма рассчитана по вашей анкете как ориентир поддержания веса. Свою цель можно задать в профиле.</p>'
      : "";
  return `<section class="card stack"><div class="between"><h2>Дневной баланс</h2>${link("/profile", "Мои цели", "ghost small")}</div>
    ${goalLabels[goal] ? `<p class="tag">Цель питания — ${e(goalLabels[goal])}</p>` : ""}
    <div class="balance-body"><div class="ring" style="--progress:${target ? Math.min(100, (energy / target) * 100) : 0}%"><div><b>${fmt(energy, 0)}</b><small>${target ? "из " + fmt(target) + " ккал" : "ккал записано"}</small></div></div><div class="bars">${keys
    .slice(1)
    .map(
      (k, i) =>
        `<p><span>${labels[i + 1]}</span><b>${fmt(d.totals[k])} / ${fmt(d.targets[k])} г</b></p><progress aria-label="${labels[i + 1]}" aria-valuetext="${fmt(d.totals[k])} из ${fmt(d.targets[k])} г" style="--bar:${["var(--green)", "var(--copper)", "var(--teal)"][i]}" value="${Math.min(d.totals[k], d.targets[k] || 1)}" max="${d.targets[k] || 1}"></progress>`,
    )
    .join("")}</div></div>${plan}${source}<p class="hint">${!d.logs.length ? "За этот день пока нет записей." : target ? (energy > target ? "Выше ориентира по записям на " : "До ориентира по записям ") + fmt(Math.abs(target - energy), 0) + " ккал." : "Дневные ориентиры КБЖУ можно задать в профиле."}</p></section>`;
}
function chart(week) {
  const values = week.filter((w) => w.value != null),
    max = Math.max(1, ...values.map((w) => w.value));
  return `<section class="card"><h2>За семь дней</h2><div class="chart" aria-label="Записанная энергия по дням">${week.map((w) => `<div title="${ds(w.day)} · ${fmt(w.value)} ккал"><span>${fmt(w.value, 0)}</span><i style="height:${w.value == null ? 2 : Math.max(4, (80 * w.value) / max)}px"></i><small>${ds(w.day, { weekday: "short" })}</small></div>`).join("")}</div><p class="hint">${values.length ? "Среднее по дням с записями: " + fmt(values.reduce((sum, w) => sum + w.value, 0) / values.length, 0) + " ккал." : "Среднее появится после первой записи."}</p></section>`;
}
function dayNav(day) {
  const active = page === "diary" ? "/diary" : "/dashboard",
    href = (d) => active + "?date=" + d;
  const weekStart = shift(day, -((new Date(day + "T12:00").getDay() + 6) % 7));
  return `<div class="card"><div class="between"><div class="row"><a class="iconbtn" aria-label="Предыдущий день" href="${href(shift(day, -1))}">${icon("left")}</a><b>${ds(day, { day: "numeric", month: "long", year: "numeric" })}</b><a class="iconbtn" aria-label="Следующий день" href="${href(shift(day, 1))}">${icon("right")}</a></div><div class="row calendar-row"><input type="date" id="calendar" aria-label="Выберите дату" value="${e(day)}">${link(active, "Сегодня, " + ds(today), "soft small")}</div></div><div class="daystrip" role="navigation" aria-label="Дни недели">${Array.from(
    { length: 7 },
    (_, i) => {
      const d = shift(weekStart, i);
      return `<a class="${day === d ? "active" : ""}" ${day === d ? 'aria-current="date"' : ""} aria-label="${ds(d, { weekday:"long", day:"numeric", month:"long" })}" href="${href(d)}"><small>${d === today ? "Сегодня" : ds(d, { weekday: "short" })}</small><b>${Number(d.slice(-2))}</b></a>`;
    },
  ).join("")}</div></div>`;
}
const methodLabel = {
  manual: "Ручной ввод",
  recipe: "Сохранённое блюдо",
  photo: "Фотоанализ",
  product: "Продукт",
};
function mealList(d) {
  return `<section class="card"><div class="between"><h2>Приёмы пищи</h2><button type="button" class="textbtn" id="meal-count">Количество приёмов</button></div>${Object.entries(
    d.meals,
  )
    .map(([k, meal]) => {
      const logs = d.logs.filter((l) => l.meal === k),
        totals = Object.fromEntries(
          keys.map((n) => [n, logs.reduce((s, r) => s + r.totals[n], 0)]),
        );
      return `<section class="meal"><div class="between"><div><div class="meal-heading"><h3>${e(meal)}</h3><button type="button" class="iconbtn" data-rename-meal="${e(k)}" aria-label="Переименовать: ${e(meal)}" title="Переименовать">${icon("edit")}</button></div>${logs.length ? `<small class="muted">${nutrients(totals)}</small>` : ""}</div><div class="actions">${Object.hasOwn(meals, k) ? `<button type="button" class="btn primary small" data-quick-for="${e(k)}">${icon("plus")}Добавить продукт</button><button type="button" class="btn outline small" data-recipes-for="${e(k)}">Из моих блюд</button>${link("/calculator?" + new URLSearchParams({ date: d.day, meal: k }), "Ингредиенты", "soft small", "plus")}` : ""}</div></div>${logs.length ? logs.map((l) => `<div class="list-item"><div class="line"><div><strong>${e(l.name)}</strong><small>${l.weight ? fmt(l.weight * l.amount) + " г" : fmt(l.amount) + " порц."} · ${e(methodLabel[l.method])} · ${e(l.time)}</small><small>${nutrients(l.totals)}</small></div><button class="iconbtn" data-edit="${l.id}" aria-label="Изменить ${e(l.name)}">${icon("edit")}</button></div><div class="actions"><button data-copy="${l.id}" class="textbtn">Копировать</button><button data-delete="${l.id}" class="textbtn">Удалить</button></div></div>`).join("") : '<p class="hint">Записей пока нет</p>'}</section>`;
    })
    .join("")}</section>`;
}
// Приём пищи по времени суток: утром завтрак, днём обед, вечером ужин.
function guessMeal(available) {
  const h = new Date().getHours();
  const want = h < 11 ? "breakfast" : h < 16 ? "lunch" : h < 21 ? "dinner" : "snack";
  return Object.hasOwn(available, want) ? want : Object.keys(available)[0];
}
export async function journal() {
  const day = params.get("date") || today,
    [d, p] = await Promise.all([
      api("/api/diary?date=" + encodeURIComponent(day)),
      api("/api/profile"),
    ]);
  const dash = page === "dashboard";
  root.innerHTML = `${head(dash ? "Здравствуйте, " + (p.answers.name || "друг") + "!" : "Дневник питания", dash ? "Питайтесь с заботой о себе." : "Ваши блюда и порции по дням.", ds(day, { weekday: "long", day: "numeric", month: "long" }))}<div class="stack-lg">${dayNav(day)}${
    dash
      ? `<div class="split">${balance(d, p.answers.goal)}${chart(d.week)}</div><div class="actions-grid"><button type="button" class="action-tile" data-quick-for="">${icon("search")}<b>Добавить продукт</b><small>Найти продукт и ввести граммы</small></button>${[
          [
            "menu",
            "bowl",
            "Генерация меню",
            "Выбрать блюда по вкусу",
          ],
          [
            "calculator",
            "calculator",
            "Рецепт по ингредиентам",
            "Своё блюдо из нескольких продуктов",
          ],
          [
            "photo-analysis",
            "camera",
            "Загрузить фото блюда",
            "Проверить состав по фото",
          ],
          [
            "assistant",
            "chat",
            "Спросить нутрициолога",
            "Личный чат о питании",
          ],
        ]
          .map(
            ([path, i, t, sub]) =>
              `<a class="action-tile" href="${e(path === "assistant" ? "/assistant" : entryPath("/" + path))}">${icon(i)}<b>${t}</b><small>${sub}</small></a>`,
          )
          .join("")}</div>`
      : balance(d, p.answers.goal)
  }<div class="split">${mealList(d)}<section class="card shelf stack"><div class="line">${face}<h2>Nutrio</h2></div><p>Хотите разобраться в своих показателях КБЖУ?</p>${link("/assistant", "Открыть чат", "outline", "chat")}</section></div></div>`;
  $$("[data-recipes-for]", root).forEach(button => {
    button.onclick = async () => {
      const meal = button.dataset.recipesFor;
      const picker = modal(d.meals[meal] + " · Мои блюда", '<div id="recipe-picker" role="status">Загружаем блюда…</div>');
      const list = $("#recipe-picker", picker);
      try {
        const { recipes } = await api("/api/recipes");
        if (!list.isConnected) return;
        const create = "/calculator?" + new URLSearchParams({ date: day, meal });
        list.innerHTML = recipes.map((recipe, i) =>
          `<button type="button" class="btn outline" data-recipe-index="${i}">${e(recipe.name)}</button>`
        ).join("") || `<p>Пока нет сохранённых блюд.</p>${link(create, "Создать блюдо", "outline")}`;
        list.className = "stack";
        $$("[data-recipe-index]", list).forEach(option => {
          option.onclick = () => {
            const recipe = recipes[Number(option.dataset.recipeIndex)];
            track("food_log_started");
            portionForm({
              name: recipe.name, day, meal,
              weight: recipe.dishWeight ? recipe.dishWeight / recipe.portions : null,
              reference: Object.fromEntries(keys.map(k => [k, recipe.totals[k] / recipe.portions])),
              unitLabel: recipe.portions > 1 ? "Одна порция по рецепту" : "Всё блюдо",
            }, async form => {
              const result = await api("/api/diary", { ...form, recipeId: recipe.id, recipeRevision: recipe.revision });
              await journal();
              return result;
            });
          };
        });
      } catch (ex) { list.textContent = ex.message; }
    };
  });
  const openQuick = (meal) =>
    quickAdd({
      day,
      meal: meal || guessMeal(d.meals),
      mealLabel: d.meals[meal],
      allergens: p.answers.allergens || [],
      onSaved: () => journal(),
    });
  $$("[data-quick-for]", root).forEach((button) => {
    button.onclick = () => openQuick(button.dataset.quickFor);
  });
  if (params.get("quick")) {
    params.delete("quick");
    history.replaceState(null, "", location.pathname + (params.toString() ? "?" + params : ""));
    openQuick(params.get("meal"));
  }
  $$("[data-rename-meal]", root).forEach(button => {
    button.onclick = () => {
      const key = button.dataset.renameMeal;
      const dialog = modal("Переименовать приём пищи", `<form class="stack">${field("name", "Название приёма пищи", d.meals[key], "text", 'required maxlength="60"')}${errors}${submit("Сохранить")}</form>`);
      const input = $("[name=name]", dialog);
      input.focus();
      input.select();
      formSubmit($("form", dialog), async data => {
        await api("/api/profile", {action: "renameMeal", meal: key, name: data.name});
        location.reload();
      });
    };
  });
  $("#meal-count").onclick = () => {
    const dlg = modal("Приёмы пищи в день", `<form class="stack">${field("meals", "Количество", p.answers.meals || 4, "number", 'required min="1" max="16" step="1"')}${errors}${submit("Сохранить")}</form>`);
    formSubmit($("form", dlg), async data => {
      await api("/api/profile", {action: "meals", meals: data.meals});
      location.reload();
    });
  };
  $("#calendar").onchange = (ev) => {
    if (ev.target.value)
      location.assign("/" + page + "?date=" + ev.target.value);
  };
  const find = (n) => d.logs.find((l) => l.id === Number(n));
  for (const act of ["edit", "copy"]) {
    $$("[data-" + act + "]", root).forEach(
      (b) =>
        (b.onclick = () => {
          const l = find(b.dataset[act]);
          portionForm(
            { ...l, mealLabel: d.meals[l.meal], method: act, day: act === "copy" ? today : l.day },
            async (form) => {
              const result = await api("/api/diary", {
                ...form,
                action: act,
                id: l.id,
                revision: l.revision,
              });
              await journal();
              return result;
            },
          );
        }),
    );
  }
  $$("[data-delete]", root).forEach(
    (b) =>
      (b.onclick = () => {
        const l = find(b.dataset.delete);
        confirmAction(
          "Удалить запись?",
          l.name + " будет удалено из дневника за " + ds(l.day) + ".",
          async () => {
            await api("/api/diary", {
              action: "delete",
              id: l.id,
              revision: l.revision,
              requestId: id(),
            });
            await journal();
          },
        );
      }),
  );
}
