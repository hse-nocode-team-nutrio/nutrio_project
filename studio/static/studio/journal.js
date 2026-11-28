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
  { name, weight, amount = 1, day = today, meal = "lunch", method = "add" },
  save,
) {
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
    }${field("amount", "Количество порций", amount, "number", 'required min="0.001" max="10000" step="any"')}<small class="muted">${weight ? "Одна порция — " + fmt(weight) + " г." : "Вес готового блюда не указан. Запись по доле порции."}</small>${field("day", "Дата", day, "date", "required")}${select("meal", "Приём пищи", Object.entries(meals), meal)}${errors}${submit("Сохранить запись")}</form>`,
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
  const energy = d.totals.kcal,
    target = d.targets.kcal;
  return `<section class="card stack"><div class="between"><h2>Дневной баланс</h2>${link("/profile", "Мои цели", "ghost small")}</div><div class="balance-body"><div class="ring" style="--progress:${target ? Math.min(100, (energy / target) * 100) : 0}%"><div><b>${fmt(energy, 0)}</b><small>${target ? "из " + fmt(target) + " ккал" : "ккал записано"}</small></div></div><div class="bars">${keys
    .slice(1)
    .map(
      (k, i) =>
        `<p><span>${labels[i + 1]}</span><b>${fmt(d.totals[k])} / ${fmt(d.targets[k])} г</b></p><progress aria-label="${labels[i + 1]}" aria-valuetext="${fmt(d.totals[k])} из ${fmt(d.targets[k])} г" style="--bar:${["var(--green)", "var(--copper)", "var(--teal)"][i]}" value="${Math.min(d.totals[k], d.targets[k] || 1)}" max="${d.targets[k] || 1}"></progress>`,
    )
    .join(
      "",
    )}</div></div><p class="hint">${!d.logs.length ? "За этот день пока нет записей." : target ? (energy > target ? "Выше ориентира по записям на " : "До ориентира по записям ") + fmt(Math.abs(target - energy), 0) + " ккал." : "Можно установить дневную цель в профиле."}</p></section>`;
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
  return `<div class="card"><div class="between"><div class="row"><a class="iconbtn" aria-label="Предыдущий день" href="${href(shift(day, -1))}">${icon("left")}</a><b>${ds(day, { day: "numeric", month: "long", year: "numeric" })}</b><a class="iconbtn" aria-label="Следующий день" href="${href(shift(day, 1))}">${icon("right")}</a></div><div class="row calendar-row"><input type="date" id="calendar" aria-label="Выберите дату" value="${e(day)}">${link(active, "Сегодня", "soft small")}</div></div><div class="daystrip" role="navigation" aria-label="Дни недели">${Array.from(
    { length: 7 },
    (_, i) => {
      const d = shift(weekStart, i);
      return `<a class="${day === d ? "active" : ""}" ${day === d ? 'aria-current="date"' : ""} aria-label="${ds(d, { weekday:"long", day:"numeric", month:"long" })}" href="${href(d)}"><small>${ds(d, { weekday: "short" })}</small><b>${Number(d.slice(-2))}</b></a>`;
    },
  ).join("")}</div></div>`;
}
const methodLabel = {
  manual: "Ручной ввод",
  recipe: "Сохранённое блюдо",
  photo: "Фотоанализ",
};
function mealList(d) {
  return `<section class="card"><div class="between"><h2>Приёмы пищи</h2><span class="tag">${d.logs.length} зап.</span></div>${Object.entries(
    meals,
  )
    .map(([k, meal]) => {
      const logs = d.logs.filter((l) => l.meal === k),
        totals = Object.fromEntries(
          keys.map((n) => [n, logs.reduce((s, r) => s + r.totals[n], 0)]),
        );
      return `<section class="meal"><div class="between"><div><h3>${e(meal)}</h3>${logs.length ? `<small class="muted">${nutrients(totals)}</small>` : ""}</div>${link("/calculator?" + new URLSearchParams({ date: d.day, meal: k }), "Добавить", "soft small", "plus")}</div>${logs.length ? logs.map((l) => `<div class="list-item"><div class="line"><div><strong>${e(l.name)}</strong><small>${l.weight ? fmt(l.weight * l.amount) + " г" : fmt(l.amount) + " порц."} · ${e(methodLabel[l.method])} · ${e(l.time)}</small><small>${nutrients(l.totals)}</small></div><button class="iconbtn" data-edit="${l.id}" aria-label="Изменить ${e(l.name)}">${icon("edit")}</button></div><div class="actions"><button data-copy="${l.id}" class="textbtn">Копировать</button><button data-delete="${l.id}" class="textbtn">Удалить</button></div></div>`).join("") : '<p class="hint">Записей пока нет</p>'}</section>`;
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
  root.innerHTML = `${head(dash ? "Здравствуйте, " + (p.answers.name || "друг") + "!" : "Дневник питания", dash ? "Посмотрим, какие блюда вы записали." : "Ваши блюда и порции по дням.", ds(day, { weekday: "long", day: "numeric", month: "long" }))}<div class="stack-lg">${dayNav(day)}${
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
            "Сфотографировать блюдо",
            "Проверить состав по фото",
          ],
          [
            "assistant",
            "chat",
            "Спросить нутрициолога",
            "Открыть диалог с Nutrio",
          ],
        ]
          .map(
            ([path, i, t, sub]) =>
              `<a class="action-tile" href="${e(path === "assistant" ? "/assistant" : entryPath("/" + path))}">${icon(i)}<b>${t}</b><small>${sub}</small></a>`,
          )
          .join("")}</div>`
      : balance(d)
  }<div class="split">${mealList(d)}<section class="card shelf stack"><div class="line">${face}<h2>Nutrio</h2></div><p>Хотите разобраться в своих показателях КБЖУ?</p>${link("/assistant", "Открыть чат", "outline", "chat")}</section></div></div>`;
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
            { ...l, method: act, day: act === "copy" ? today : l.day },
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
