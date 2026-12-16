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
  meals,
  nutrients,
  id,
} from "./ui.js";

export function portionForm(
  { name, weight, amount = 1, day = today, meal = "lunch", mealLabel, method = "add" },
  save,
) {
  const choices = { ...meals };
  if (mealLabel && !choices[meal]) choices[meal] = mealLabel;
  const selected = choices[meal] ? meal : Object.keys(choices)[0];
  const m = modal(
    method === "copy"
      ? "Копировать запись"
      : method === "edit"
        ? "Изменить запись"
        : "Добавить в дневник",
    `<form class="stack"><h3>${e(name)}</h3>${
      weight
        ? select(
            "unit",
            "Единицы",
            [
              [1, "Порции"],
              [2, "Граммы"],
            ],
            1,
          )
        : ""
    }${field("amount", "Количество порций", amount, "number", 'required min="0.001" max="10000" step="any"')}<small class="muted">${weight ? "Одна порция — " + fmt(weight) + " г." : "Вес готового блюда не указан. Запись по доле порции."}</small>${field("day", "Дата", day, "date", "required")}${select("meal", "Приём пищи", Object.entries(choices), selected)}${errors}${submit("Сохранить запись")}</form>`,
  );
  const unit = $("[name=unit]", m);
  if (unit)
    unit.onchange = () => {
      const a = $("[name=amount]", m);
      a.value = Number(
        (Number(a.value) * (unit.value === "2" ? weight : 1 / weight)).toFixed(
          5,
        ),
      );
      a.previousSibling.textContent =
        unit.value === "2" ? "Вес порции, г" : "Количество порций";
      a.max = unit.value === "2" ? 1000000 : 10000;
    };
  const requestId = id();
  formSubmit($("form", m), async (d) => {
    const result = await save({
      ...d,
      amount: Number(d.amount) / (d.unit === "2" ? weight : 1),
      requestId,
    });
    closeModal();
    toast(
      result?.warnings?.length
        ? "Запись сохранена. Возможный аллерген: " + result.warnings.join(", ")
        : "Запись сохранена",
    );
    return result;
  });
}
function balance(d) {
    const nutrients = [
    {
      key: "kcal",
      label: "Калории",
      unit: "ккал",
      color: "var(--green)",
    },
    {
      key: "protein",
      label: "Белки",
      unit: "г",
      color: "var(--green)",
      hint: "Помогают строить и восстанавливать мышцы и ткани."
    },
    {
      key: "fat",
      label: "Жиры",
      unit: "г",
      color: "var(--copper)",
      hint: "Дают энергию и помогают усваивать витамины."
    },
    {
      key: "carbs",
      label: "Углеводы",
      unit: "г",
      color: "var(--teal)",
      hint: "Основной источник энергии для организма."
    },
  ];

  const energy = d.totals.kcal;
  const target = d.targets.kcal;

  
  const analysis = nutrients.map(n => {
    const value = Number(d.totals[n.key] || 0);
    const goal = Number(d.targets[n.key] || 0);

    if (!goal) {
      return {
        ...n,
        value,
        goal,
        percent: null,
        remaining: null,
        status: "no-goal",
        message: "Дневной ориентир не установлен."
      };
    }

    const difference = goal - value;
    const percent = Math.round(value / goal * 100);

    if (difference < 0) {
      return {
        ...n,
        value,
        goal,
        percent,
        remaining: 0,
        status: "exceeded",
        message: `Превышение на ${fmt(Math.abs(difference))} ${n.unit}.`
      };
    }

    if (difference === 0) {
      return {
        ...n,
        value,
        goal,
        percent,
        remaining: 0,
        status: "reached",
        message: "Дневной ориентир достигнут."
      };
    }

    return {
      ...n,
      value,
      goal,
      percent,
      remaining: difference,
      status: "in-progress",
      message: `Осталось ${fmt(difference)} ${n.unit}.`
    };
  });

  const exceeded = analysis.filter(n => n.status === "exceeded");

  const analysisSummary = !d.logs.length
    ? "Добавьте продукты в дневник, чтобы получить анализ."
    : exceeded.length
      ? "Есть превышение дневного ориентира: " +
        exceeded.map(n => n.label.toLowerCase()).join(", ") + "."
      : "На данный момент превышений дневных ориентиров нет.";


  return `<section class="card stack">
    <div class="between">
      <h2>Дневной баланс</h2>
      ${link("/profile", "Мои цели", "ghost small")}
    </div>

    <div class="balance-body">
      <div class="ring" style="--progress:${
        target ? Math.min(100, (energy / target) * 100) : 0
      }%">
        <div>
          <b>${fmt(energy, 0)}</b>
          <small>${target ? "из " + fmt(target) + " ккал" : "ккал записано"}</small>
        </div>
      </div>

      <div class="bars">
        ${nutrients.map(n => {
          const value = Number(d.totals[n.key] || 0);
          const goal = Number(d.targets[n.key] || 0);
          const percent = goal ? Math.round(value / goal * 100) : 0;

          return `
            <div class="nutrient-progress">
              <p>
                <span class="nutrient-label">
  ${n.hint
    ? `<button type="button" class="metric-hint" data-nutrient="${n.key}" title="${e(n.hint)}" aria-label="Подробнее: ${e(n.label)}">${n.label} ⓘ</button>`
    : n.label}
</span>
                <b>${fmt(value)} / ${goal ? fmt(goal) : "—"} ${n.unit}</b>
              </p>
              <progress
                aria-label="${n.label}"
                value="${goal ? Math.min(value, goal) : 0}"
                max="${goal || 1}"
                style="--bar:${n.color}">
              </progress>
              <small>${goal ? percent + "% от дневной нормы" : "Цель не установлена"}</small>
            </div>
          `;
        }).join("")}
      </div>
    </div>

    
    <p class="hint">
      ${!d.logs.length
        ? "За этот день пока нет записей."
        : "Баланс рассчитан по продуктам, добавленным в дневник."}
    </p>

    
<section class="nutrition-analysis">
  <h3>Интерпретация дневного баланса</h3>

  <p class="hint">${e(analysisSummary)}</p>

  ${analysis.map(n => `
    <p>
      <b>${e(n.label)}:</b>
      ${n.percent === null
        ? e(n.message)
        : `Выполнено ${n.percent}%. ${e(n.message)}`}
    </p>
  `).join("")}
  </section>`;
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
      return `<section class="meal"><div class="between"><div><div class="meal-heading"><h3>${e(meal)}</h3><button type="button" class="iconbtn" data-rename-meal="${e(k)}" aria-label="Переименовать: ${e(meal)}" title="Переименовать">${icon("edit")}</button></div>${logs.length ? `<small class="muted">${nutrients(totals)}</small>` : ""}</div><div class="actions">${Object.hasOwn(meals, k) ? `<button type="button" class="btn outline small" data-recipes-for="${e(k)}">Из моих блюд</button>${link("/calculator?" + new URLSearchParams({ date: d.day, meal: k }), "Ингредиенты", "soft small", "plus")}` : ""}</div></div>${logs.length ? logs.map((l) => `<div class="list-item"><div class="line"><div><strong>${e(l.name)}</strong><small>${l.weight ? fmt(l.weight * l.amount) + " г" : fmt(l.amount) + " порц."} · ${e(methodLabel[l.method])} · ${e(l.time)}</small><small>${nutrients(l.totals)}</small></div><button class="iconbtn" data-edit="${l.id}" aria-label="Изменить ${e(l.name)}">${icon("edit")}</button></div><div class="actions"><button data-copy="${l.id}" class="textbtn">Копировать</button><button data-delete="${l.id}" class="textbtn">Удалить</button></div></div>`).join("") : '<p class="hint">Записей пока нет</p>'}</section>`;
    })
    .join("")}</section>`;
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
      ? `<div class="split">${balance(d)}${chart(d.week)}</div><div class="actions-grid">${[
          [
            "calculator",
            "calculator",
            "Добавить еду вручную",
            "Ингредиенты и порции",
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
            "ИИ-нутрициолог в разработке",
          ],
        ]
          .map(
            ([path, i, t, sub]) =>
              `<a class="action-tile" href="${e(path === "assistant" ? "/assistant" : entryPath("/" + path))}">${icon(i)}<b>${t}</b><small>${sub}</small></a>`,
          )
          .join("")}</div>`
      : balance(d)
  }<div class="split">${mealList(d)}<section class="card shelf stack"><div class="line">${face}<h2>Nutrio</h2></div><p>Хотите разобраться в своих показателях КБЖУ?</p>${link("/assistant", "Открыть чат", "outline", "chat")}</section></div></div>`;
  const nutrientDetails = {
  protein: {
    title: "Белки",
    text: "Нужны для роста и восстановления мышц и тканей, а также для работы иммунной системы. Источники: мясо, рыба, яйца, творог и бобовые."
  },
  fat: {
    title: "Жиры",
    text: "Дают энергию, участвуют в работе гормональной системы и помогают усваивать витамины A, D, E и K. Источники: орехи, авокадо, масла и рыба."
  },
  carbs: {
    title: "Углеводы",
    text: "Основной источник энергии для мозга и мышц. Источники: крупы, фрукты, овощи, хлеб и картофель."
  }
};

  $$("[data-nutrient]", root).forEach(button => {
    button.onclick = () => {
      const item = nutrientDetails[button.dataset.nutrient];
      if (!item) return;

      modal(item.title, `<p>${e(item.text)}</p>`);
    };
  });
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
              weight: recipe.cookedWeight ? recipe.cookedWeight / recipe.portions : null,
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
