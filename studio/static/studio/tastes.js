import { $, $$, e, diets, allergens, fmt, root, api, link, submit, errors, formSubmit, toast } from "./ui.js";
import { pickerMarkup, bindPickers } from "./preferences.js";

const dietInfo = [
  ["🍽️", "Ем всё", "Без специальных ограничений"],
  ["🥗", "Вегетарианское", "Без мяса и рыбы"],
  ["🌱", "Веганское", "Только растительное"],
  ["🐟", "Пескетарианское", "Рыба и морепродукты, без мяса"],
  ["✍️", "Другое", "Уточните пожелания к меню"],
];
const allergyIcons = ["🥛","🥚","🥜","🌰","🐟","🦐","🦪","🌾","🫘","🫙","🌾","🥛","🦞"];
const restrictions = [...allergens, "Глютен", "Лактоза", "Морепродукты"];
export const norm = s => s.trim().toLowerCase().replaceAll("ё", "е").replace(/\s+/g," ");
export const checked = name => $$(`[name="${name}"]:checked`, root).map(input => input.value);

export function tile(name, value, selected, emoji, label=value, hint="", type="checkbox") {
  return `<label class="food-tile">
    <input type="${type}" name="${name}" value="${e(value)}" ${selected ? "checked" : ""}>
    ${emoji ? `<span aria-hidden="true">${e(emoji)}</span>` : ""}<b>${e(label)}</b>
    ${hint ? `<small>${e(hint)}</small>` : ""}</label>`;
}
export function dietTiles(a) {
  return `<div class="food-tiles diet-tiles">${diets.map((diet, i) =>
    tile("diet", diet, diet === (a.diet || diets[0]), ...dietInfo[i], "radio")).join("")}</div>`;
}
export function allergyTiles(a) {
  const values = a.allergens || [];
  return `<div class="food-tiles">${restrictions.map((v, i) =>
    tile("allergy", v, values.includes(v), allergyIcons[i])).join("")}</div>
    <label>Другие ограничения через запятую<input name="other" value="${e(values.filter(v => !restrictions.includes(v)).join(", "))}"></label>`;
}
export function readAllergies() {
  const extras = $('[name=other]').value.split(",").map(s => s.trim()).filter(Boolean);
  return [...new Set([...checked("allergy"), ...extras])];
}
export function tasteSummary(a) {
  return `<div class="pref-summary stack">${[["likes","Люблю"],["dislikes","Не люблю"],["allergens","Аллергии и ограничения"]].map(([key,title]) =>
    `<div><h3>${title} · ${a[key]?.length || 0}</h3><div class="chips">${a[key]?.map(v => `<span class="chip">${e(v)}</span>`).join("") || '<small class="muted">Пока ничего не выбрано</small>'}</div></div>`).join("")}</div>`;
}
export function goalDetails(a) {
  const plan = a.menuSetup;
  return plan?.weightGoal ? `<p>Желаемый вес — <b>${fmt(plan.weightGoal)} кг</b> · ${fmt(plan.pace)} кг в неделю</p>` : "";
}
export function tasteProfile(a, header) {
  const params = new URLSearchParams(location.search);
  const meals = params.getAll("meal");
  const back = meals.length ? "/menu?" + new URLSearchParams(meals.map(key => ["meal", key])) : "/menu";
  root.innerHTML = `${header}<form class="card stack tastes-edit">
    <div class="between"><h2>Пищевые предпочтения</h2>${link(back, meals.length ? "Вернуться к меню" : "Генерация меню","soft small","bowl")}</div>
    <p class="hint">Здесь хранятся ответы из анкеты и оценки блюд. Нажмите ×, чтобы убрать выбор.</p>
    ${pickerMarkup("likes")}${pickerMarkup("dislikes")}
    <h3 id="allergies">Аллергии и ограничения</h3>${allergyTiles(a)}<h3>Тип питания</h3>${dietTiles(a)}
    ${errors}${submit(meals.length ? "Сохранить и вернуться к меню" : "Сохранить предпочтения")}</form>`;
  const values = bindPickers(a);
  if (["#dislikes", "#allergies"].includes(location.hash)) $(location.hash).scrollIntoView();
  formSubmit($("form", root), async d => {
    const saved = await api("/api/profile", {action:"tastes", likes:values("likes"), dislikes:values("dislikes"),
      diet:d.diet, allergens:readAllergies()});
    if (meals.length) return location.assign(back);
    tasteProfile(saved.answers, header);
    toast("Предпочтения сохранены");
  });
}
