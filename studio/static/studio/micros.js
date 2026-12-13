import { $, e, field, fmt, formSubmit, api, modal, closeModal, errors, submit, toast, ds } from "./ui.js";

export const definitions = JSON.parse($("#micro-definitions").textContent);
const entries = Object.entries(definitions);
const featuredKeys = ["fiber", "e", "b2", "b9", "c"];
const otherKeys = Object.keys(definitions).filter(key => !featuredKeys.includes(key));

function otherVitamins(content) {
  return `<details class="micro-details"><summary>Остальные витамины (${otherKeys.length})</summary>${content}</details>`;
}

const referenceLink = "https://www.fda.gov/food/nutrition-facts-label/daily-value-nutrition-and-supplement-facts-labels";

function shortName(key) {
  return key === "fiber" ? "Клетчатка" : "Витамин " + key.toUpperCase();
}
function amount(key, value) {
  return value == null ? "Нет данных" : fmt(value, 3) + " " + definitions[key][1];
}
export function fromRows(rows, factor = 1) {
  const values = {}, known = {};
  for (const row of rows) {
    if (!(row.grams > 0)) continue;
    for (const [key, value] of Object.entries(row.micros || {})) {
      if (!(key in definitions) || value == null) continue;
      values[key] = (values[key] || 0) + value * row.grams * factor / 100;
      known[key] = (known[key] || 0) + 1;
    }
  }
  return { values, known, count: rows.length };
}
export function combine(items) {
  const values = {}, known = {};
  let count = 0;
  for (const item of items) {
    count += item.count;
    for (const [key, value] of Object.entries(item.values)) {
      values[key] = (values[key] || 0) + value;
      known[key] = (known[key] || 0) + item.known[key];
    }
  }
  return { values, known, count };
}
function remaining(summary, key, target) {
  const value = summary.values[key];
  if (!summary.count) return { text: "Нет записей" };
  if (value == null) return { text: "Нет данных" };
  const partial = summary.known[key] < summary.count;
  const delta = Math.max(0, target - value);
  if (delta <= 0.00000001) return { text: "Ориентир достигнут", percent: 0 };
  const quantity = delta < 0.001 ? "менее 0,001 " + definitions[key][1] : amount(key, delta);
  return {
    text: partial ? "До " + quantity + " · неполные данные" : "Ещё " + quantity,
    percent: 100 * delta / target,
    partial,
  };
}
function remainingBar(result, key) {
  if (result.percent == null) return "";
  const percent = result.percent > 0 && result.percent < 1 ? "менее 1" : fmt(result.percent, 1);
  const label = (result.partial ? "Осталось до " : "Осталось ") + percent + "%";
  return `<div class="micro-remaining${result.partial ? " partial" : ""}"><progress max="100" value="${result.percent}" aria-label="До ориентира: ${shortName(key)}" aria-valuetext="${label}"></progress><small>${label}</small></div>`;
}
export function breakdown(summary, title = "Клетчатка и витамины") {
  if (!summary?.count) return "";
  const rows = entries.map(([key, [name]]) =>
    `<tr><th scope="row">${name}</th><td>${amount(key, summary.values[key])}</td><td>${summary.known[key] || 0} из ${summary.count}</td></tr>`).join("");
  return `<details class="micro-details"><summary>${e(title)}</summary><div class="micro-scroll"><table><thead><tr><th>Нутриент</th><th>Учтено</th><th>Ингредиенты с данными</th></tr></thead><tbody>${rows}</tbody></table></div></details>`;
}
function dailyTable(summary, targets) {
  const caption = "Все показатели за день";
  const rows = [...featuredKeys, ...otherKeys].map(key => {
    const [name] = definitions[key];
    const value = summary.values[key], known = summary.known[key] || 0;
    const result = remaining(summary,key,targets[key]);
    return `<tr><th scope="row">${name}</th><td>${amount(key,value)}</td><td>${amount(key,targets[key])}</td><td><strong>${result.text}</strong>${remainingBar(result,key)}${known < summary.count ? `<small>Учтено ингредиентов: ${known} из ${summary.count}</small>` : ""}</td></tr>`;
  }).join("");
  return `<details class="micro-details"><summary>${caption}</summary><div class="micro-scroll daily-micro-table"><table aria-label="${caption}"><thead><tr><th>Нутриент</th><th>Учтено</th><th>Дневной ориентир</th><th>До ориентира</th></tr></thead><tbody>${rows}</tbody></table></div></details>`;
}
export function dailyPanel(d) {
  const summary = d.totals.micros, targets = d.microTargets || {};
  const highlights = featuredKeys.map(key => {
    const value = summary.values[key], target = targets[key];
    const name = shortName(key);
    let progress = '<small class="micro-completion">Нет данных для расчёта</small>';
    if (value != null && target > 0) {
      const percent = 100 * value / target;
      const partial = summary.known[key] < summary.count;
      const label = partial ? "Учтено не менее" : "Выполнено";
      const percentText = percent > 0 && percent < 0.1 ? "менее 0,1" : fmt(percent, 1);
      const caption = partial && percent < 0.1 && percent > 0 ? "Учтена часть ориентира" : `${label} ${percentText}%`;
      progress = `<div class="micro-completion"><small>${caption}</small><progress max="100" value="${Math.min(100, percent)}" aria-label="${name}: выполнение ориентира" aria-valuetext="${caption}"></progress></div>`;
    }
    return `<div class="micro-stat"><span>${name}</span><strong>${value == null ? "—" : fmt(value, 2)} <small>${definitions[key][1]}</small></strong><small>Ориентир: ${amount(key,target)}</small>${progress}</div>`;
  }).join("");
  return `<section class="card micro-day" id="nutrients"><div class="between"><div><p class="micro-date">${ds(d.day, {day:"numeric",month:"long"})}</p><h2>Клетчатка и витамины</h2></div><a class="textbtn" href="/profile#micro-targets">Дневные ориентиры ↗</a></div>${summary.count ? `<div class="micro-band">${highlights}</div>` : '<p class="empty">За этот день пока нет записей приемов пищи.</p>'}<p class="hint">По умолчанию используются <a class="textbtn" href="${referenceLink}" target="_blank" rel="noopener">справочные значения FDA</a>. Свои значения можно задать в профиле.</p>${dailyTable(summary, targets)}</section>`;
}
export function microFields(values = {}, prefix = "nut_") {
  return entries.map(([key, [name, unit]]) =>
    field(prefix + key, name + ", " + unit, values[key] ?? "", "number", 'min="0" step="any" placeholder="Нет данных"')
  ).join("");
}
export function collectMicros(data) {
  return Object.fromEntries(entries.filter(([key]) => data["nut_" + key] != null && data["nut_" + key] !== "")
    .map(([key]) => [key, Number(data["nut_" + key])]));
}
export function profileCard(targets) {
  const goals = keys => `<ul class="micro-goals">${keys.map(key =>
    `<li><span>${shortName(key)}</span><b>${amount(key,targets[key])}</b></li>`
  ).join("")}</ul>`;
  return `<section class="card stack" id="micro-targets"><h2>Дневные ориентиры</h2><p>Здесь вы можете изменить ориентиры для клетчатки и витаминов.</p>${goals(featuredKeys)}${otherVitamins(goals(otherKeys))}<button type="button" class="btn outline" id="edit-micro-targets">Настроить ориентиры</button></section>`;
}
export function editTargets(targets, refresh) {
  const dialog = modal("Дневные ориентиры", `<form class="stack"><p>Задайте свои значения или подставьте справочные значения FDA для маркировки продуктов (от 4 лет). Пустое поле возвращает справочный ориентир.</p><div class="actions"><button type="button" class="btn soft" id="use-reference">Подставить справочные</button><a class="textbtn" href="${referenceLink}" target="_blank" rel="noopener">Таблица FDA ↗</a></div><div class="form-grid">${microFields(targets)}</div>${errors}${submit("Сохранить ориентиры")}</form>`);
  const form = $("form", dialog);
  $("#use-reference", dialog).onclick = () => entries.forEach(([key, [, , target]]) => form.elements["nut_" + key].value = target);
  formSubmit(form, async data => {
    await api("/api/profile", {action:"microTargets", values:collectMicros(data)});
    closeModal();
    await refresh();
    toast("Дневные ориентиры сохранены");
  });
}
