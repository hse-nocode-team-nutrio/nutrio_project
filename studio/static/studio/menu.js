import { $, $$, root, e, api, btn, link, errors, submit, formSubmit, fmt, id, today, shift, ds,
  keys, goalLabels, goalsFields, entryPath, toast } from "./ui.js";
import { checked, tile, dietTiles, goalDetails } from "./tastes.js";
import { pickerMarkup, bindPickers } from "./preferences.js";
import { openRecipe } from "./recipe-guide.js";
import { dishPhoto } from "./dish-cards.js";

const steps = [
  ["Приёмы пищи", "На какие приёмы пищи составить меню?", "Выберите от двух до шести. Их названия и количество можно изменить в профиле."],
  ["Выбор", "Добавить или исключить продукты?", "Необязательно. Нажатие на строку выбирает позицию, повторное — снимает. Исключения действуют только на это меню и не меняют профиль."],
  ["Питание", "Как вы питаетесь?", "Выбранный тип питания сохранится в профиле."],
  ["Цель", "Какая у вас цель?", "Выбранная цель сохранится в профиле и будет действовать в следующих меню. Если измените её здесь — она обновится и в профиле."],
  ["Напитки", "Пьёте кофе, матчу или какао?", "Выберите привычные напитки и укажите общую частоту."],
  ["Порции", "На скольких человек готовим?", "Покажем количество продуктов для всех и КБЖУ одной порции."],
  ["График", "В какие дни вы готовите?", "Выберите ближайшие дни готовки. Составим меню на один день, начиная с первой выбранной даты."],
  ["Проверка", "Проверьте настройки меню", "Дневные ориентиры относятся к одной взрослой порции каждого выбранного блюда."],
];
const week = Array.from({length:7}, (_,i) => shift(today,i+1));
const drinks = ["Латте","Капучино","Американо","Цикорий","Матча-латте","Какао"];
const frequencies = ["1 раз в день","2 раза в день","3 раза в день","1 раз в неделю","2 раза в неделю"];
const budgets = ["До 7 000 ₽","7 000–10 000 ₽","10 000–13 000 ₽","Без ограничения"];
const radios = (name, choices, value, symbols=[]) => `<div class="food-tiles compact">${choices.map((v,i) =>
  tile(name,v,value===v,symbols[i],v,"","radio")).join("")}</div>`;
const counter = (name,label,value,min,max) => `<div class="counter between">
  <b>${label}</b><div><button type="button" aria-label="Уменьшить — ${label}">−</button>
  <input type="number" aria-label="${label}" name="${name}" value="${value}" min="${min}" max="${max}" required>
  <button type="button" aria-label="Увеличить — ${label}">+</button></div></div>`;

function weightOptions(a, setup) {
  const sign = a.goal === "gain" ? 1 : -1;
  const weight = Number(a.weight);
  if (!weight || a.goal === "healthy" || weight + sign * .1 < 30 || weight + sign * .1 > 350)
    return '<p class="hint">Для этой цели достаточно дневных ориентиров КБЖУ.</p>';
  const min = sign === 1 ? weight + .1 : 30;
  const max = sign === 1 ? 350 : weight - .1;
  const value = setup.weightGoal || Math.min(max, Math.max(min, weight + sign * 2));
  return `<label class="check"><input type="checkbox" name="track" ${setup.weightGoal ? "checked" : ""}>Указать желаемый вес и темп</label>
    <div id="weight-plan" class="stack" ${setup.weightGoal ? "" : "hidden"}>
    <label class="weight-value">Желаемый вес, кг<input type="number" name="weightGoal" value="${value.toFixed(1)}" step="0.1" min="${min.toFixed(1)}" max="${max.toFixed(1)}"></label>
    <input type="range" aria-label="Желаемый вес" min="${min.toFixed(1)}" max="${max.toFixed(1)}" value="${value.toFixed(1)}" step="0.1">
    <h3>Темп в неделю</h3>
    <div class="food-tiles compact">${[.2,.4,.5].map(rate => tile("pace",rate,rate===(setup.pace||.2),"",
      (sign===1?"+":"−")+fmt(rate)+" кг","","radio")).join("")}</div>
    <p class="plan-note" id="projection" aria-live="polite"></p>
    <p class="hint">Это расчёт по выбранному темпу. Фактический срок может отличаться. КБЖУ автоматически не меняются.</p></div>`;
}
function bindWeight(a, setup) {
  const host = $("#weight-options");
  function reset() {
    const goal = checked("goal")[0];
    host.innerHTML = weightOptions({...a, goal}, goal === a.goal ? setup : {});
    const track = $("[name=track]");
    if (!track) return;
    const field = $("[name=weightGoal]"), slider = $("input[type=range]",host);
    function projection() {
      field.disabled = !track.checked;
      field.required = track.checked;
      $("#weight-plan").hidden = !track.checked;
      const diff = Math.abs(+field.value - a.weight);
      const days = Math.ceil(diff * 7 / +checked("pace")[0] - 1e-8);
      $("#projection").textContent = field.value && field.validity.valid ?
        `Разница ${fmt(diff)} кг · примерно к ${ds(shift(today,days), {day:"numeric",month:"long",year:"numeric"})}` : "Укажите желаемый вес.";
    }
    host.oninput = ev => {
      if (ev.target === field) slider.value = field.value;
      if (ev.target === slider) field.value = slider.value;
      projection();
    };
    projection();
  }
  $$("[name=goal]").forEach(b => b.onchange = reset);
  reset();
}

export async function planner() {
  const [config, p] = await Promise.all([api("/api/menu"), api("/api/profile")]);
  const mode = config.quotaLimited ? "Подбор по каталогу · лимит ИИ" :
    config.local ? "Подбор по каталогу · без ИИ" : "Подбор с ИИ";
  const a = {likes:[],dislikes:[],allergens:[],goal:"healthy", ...p.answers};
  const saved = a.menuSetup || {};
  const plan = {adults:1,children:0,budget:budgets[3],repeat:1,drinks:[],frequency:frequencies[0],sugar:0,
    ...saved, meals:(saved.meals || Object.keys(config.meals).slice(0,4)).filter(k => k in config.meals),
    days:(saved.days || []).filter(d => week.includes(d))};
  if (!plan.days.length) plan.days = [week[0]];
  if (!plan.meals.length) plan.meals = Object.keys(config.meals).slice(0,4);
  const returning = new URLSearchParams(location.search).getAll("meal").filter(k => Object.hasOwn(config.meals, k));
  if (returning.length) plan.meals = [...new Set(returning)];
  const profileLink = (section, label) => {
    const params = new URLSearchParams({tab:"tastes"});
    plan.meals.forEach(k => params.append("meal", k));
    return `<a class="ghost" href="/profile?${params}#${section}">${e(label)}</a>`;
  };
  let page = 0, dispose, wishes = "", readChoices = null;
  const mealLabels = () => plan.meals.map(k => config.meals[k]).join(" · ");
  const screens = [
    () => `<div class="food-tiles diet-tiles">${Object.entries(config.meals).map(([k,label],i) =>
      tile("meals",k,plan.meals.includes(k),["🍳","🍲","🥗","🍎"][i]||"🍽️",label)).join("")}</div>
      <div class="plan-note"><b>${mode}</b><p>${a.likes.length} любимых · ${a.dislikes.length} нелюбимых · ${e(a.diet)}</p>
      ${link("/profile?tab=tastes","Открыть в профиле","ghost small")}</div>
      ${Object.keys(config.meals).length < 2 ? link("/profile","Настроить приёмы пищи") : ""}
      ${config.latest ? btn("latest","Открыть последнее меню","outline small") : ""}`,
    () => `${pickerMarkup("include")}${pickerMarkup("exclude")}
      <p class="hint">Выбранные в «Добавить» продукты генератор постарается включить хотя бы в одно блюдо.
      Исключённые продукты не попадут в это меню, но останутся в вашем профиле.</p>`,
    () => `${dietTiles(a)}
      <p class="hint">Учтём ваши ответы из анкеты. В профиле можно изменить
        ${profileLink("allergies", "аллергии и ограничения")} и ${profileLink("dislikes", "список «Не люблю»")}.</p>`,
    () => `<div class="food-tiles compact">${Object.entries(goalLabels).map(([v,label]) =>
      tile("goal",v,v===a.goal,"",label,"","radio")).join("")}</div><div class="stack" id="weight-options"></div>`,
    () => `${radios("hasDrinks",["Нет","Да"],plan.drinks.length?"Да":"Нет")}
      <div id="cups" class="stack"><div class="food-tiles drink-grid">${drinks.map((v,i) => tile("drinks",v,plan.drinks.includes(v),["☕","☕","☕","🫖","🍵","🍫"][i])).join("")}</div>
      <h3>Как часто?</h3>${radios("frequency",frequencies,plan.frequency || frequencies[0])}
      ${counter("sugar","Ложек сахара на чашку",plan.sugar || 0,0,10)}</div>`,
    () => `${counter("adults","Взрослые",plan.adults,1,12)}${counter("children","Дети",plan.children,0,12)}
      <h3>Бюджет на неделю для всех</h3>${radios("budget",budgets,plan.budget,["🥕","🧺","🧀","✨"])}
      <p class="hint">Бюджет служит ориентиром для выбора продуктов. Цен магазинов в каталоге нет.</p>`,
    () => `<div class="food-tiles cook-dates">${week.map(day => tile("days",day,plan.days.includes(day),"",
      ds(day,{day:"numeric",month:"short"}),ds(day,{weekday:"short"}))).join("")}</div>
      <h3>Сколько раз за день можно есть одно блюдо?</h3>${radios("repeat",[1,2,3],plan.repeat)}
      <p class="hint">Если готовите впрок, разрешите два или три повтора.</p>`,
    () => `<div class="plan-note stack"><b>${e(mealLabels())}</b><p>${e(a.diet)} · ${e(goalLabels[a.goal])}</p>${goalDetails({...a,menuSetup:plan})}
      <p>Взрослых — ${plan.adults}, детей — ${plan.children} · ${e(plan.budget)} в неделю</p>
      <p>Готовка — ${plan.days.map(d=>ds(d)).join(", ")} · до ${plan.repeat} раз за день</p>
      ${plan.include?.length ? `<p>Добавить в меню: ${e(plan.include.join(", "))}</p>` : ""}
      ${plan.exclude?.length ? `<p>Исключить в этом меню: ${e(plan.exclude.join(", "))}</p>` : ""}
      ${plan.drinks.length ? `<p>${e(plan.drinks.join(", "))} · ${e(plan.frequency)} · сахар, ложек на чашку — ${plan.sugar}</p>` : ""}</div>
      <p class="hint">Если до цели не хватит калорий, предложим перекусы или дополнительное блюдо без готовки. Их можно заменить или убрать.</p>
      <h3>Дневные ориентиры КБЖУ</h3>${goalsFields(plan.targets?.kcal ? plan.targets : config.targets)}
      ${p.estimate.kcal ? btn("estimate","Подставить оценку поддержания · "+fmt(p.estimate.kcal)+" ккал","soft small") : ""}
      <label>Дополнительные пожелания<textarea name="preferences" maxlength="500" rows="2" placeholder="Например, готовка до 30 минут">${e(wishes)}</textarea></label>
      <p class="hint">${mode}. ${config.local ? "Свободный текст и напитки доступны для ИИ-подбора." : "Если у ИИ закончится лимит, меню подберём по каталогу с учётом профиля."} Проверяйте состав при аллергии.</p>`,
  ];
  function read(d) {
    if (page === 0) plan.meals = checked("meals");
    if (page === 1 && readChoices) {
      plan.include = readChoices("include");
      plan.exclude = readChoices("exclude");
    }
    if (page === 4) {
      plan.drinks = d.hasDrinks === "Да" ? checked("drinks") : [];
      plan.frequency = d.frequency;
      plan.sugar = Number(d.sugar);
    }
    if (page === 5) Object.assign(plan,{adults:+d.adults,children:+d.children,budget:d.budget});
    if (page === 6) Object.assign(plan,{days:checked("days"),repeat:+d.repeat});
    if (page === 7) {
      plan.targets = Object.fromEntries(keys.map(k=>[k,d[k]]));
      wishes = d.preferences;
    }
  }
  function show(n) {
    const backwards = n < page;
    dispose?.();
    dispose = null;
    page = n;
    const [label,title,hint] = steps[n];
    root.innerHTML = `<div class="planner">
      <div class="between"><div class="eyebrow">Генерация меню</div><small>${label} · ${n+1} из ${steps.length}</small></div>
      <progress aria-label="Шаги меню" max="${steps.length}" value="${n+1}"></progress>
      <form class="card stack" id="menu-form">
        <h1>${title}</h1><p class="muted">${hint}</p>${screens[n]()}
        ${errors}<div id="menu-buttons" class="between">
          ${n ? btn("prev","Назад","outline") : saved.meals ? btn("fast","К проверке","outline") : ""}
          ${submit(n===7 ? "Сгенерировать меню" : "Дальше")}</div>
      </form><div id="menu-result-wrap"></div></div>`;
    const form = $("#menu-form");
    window.scrollTo(0,0);
    if (n) $("#prev").onclick = () => {
      if (form.dataset.busy) return;
      read(Object.fromEntries(new FormData(form)));
      show(n-1);
    };
    if ($("#fast")) $("#fast").onclick = () => { form.dataset.fast = "yes"; form.requestSubmit(); };
    if ($("#latest")) $("#latest").onclick = () => showJob(config.latest);
    if (n===1) readChoices = bindPickers({...a, include:plan.include || [], exclude:plan.exclude || []});
    if (n===3) bindWeight(a,plan);
    if (n===4) {
      const sync = () => $("#cups").hidden = checked("hasDrinks")[0] === "Нет";
      $$("[name=hasDrinks]").forEach(b=>b.onchange=sync);
      sync();
    }
    $$(".counter").forEach(box=>{
      const field = $("input",box);
      $$("button",box).forEach((b,i)=>b.onclick=()=>i ? field.stepUp() : field.stepDown());
    });
    if (n===7) {
      keys.forEach(k => { const f = $(`[name=${k}]`); f.required = true; f.min = k==="kcal" ? 1200 : 1; });
      if ($("#estimate")) $("#estimate").onclick = () => keys.forEach(k=>$(`[name=${k}]`).value=p.estimate[k]);
    }
    formSubmit(form, async d=>{
      const fast = form.dataset.fast;
      delete form.dataset.fast;
      read(d);
      if (n===0 && (plan.meals.length<2 || plan.meals.length>6)) throw Error("Выберите от двух до шести приёмов пищи.");
      if (n===2 || n===3) {
        const updates = n===2 ? {diet:d.diet} : {goal:d.goal, weightGoal:d.track ? +d.weightGoal : null, pace:+d.pace};
        const response = await api("/api/profile",{action:"tastes", ...updates});
        Object.assign(a,response.answers);
        if (n===3) {
          plan.weightGoal = d.track ? +d.weightGoal : null;
          plan.pace = d.track ? +d.pace : null;
        }
      }
      if (n===4 && d.hasDrinks==="Да" && !plan.drinks.length) throw Error("Отметьте хотя бы один напиток.");
      if (n===6 && !plan.days.length) throw Error("Выберите день готовки.");
      if (n<7) return show(fast ? 7 : n+1);
      const {include = [], exclude = [], ...setup} = plan;
      await api("/api/profile",{action:"menuSetup",setup});
      const job = await api("/api/menu/generate",{requestId:id(), meals:plan.meals, targets:plan.targets, preferences:wishes, include, exclude});
      await showJob(job.id);
    });
  }
  show(returning.length ? 2 : 0);
}

function snackMarkup({menu, accepted}) {
  const {extras=[], snackCount=0, snackIndex} = menu;
  if (!snackCount || (!extras.length && accepted !== null)) return "";
  const kcal = extras.reduce((sum, meal)=>sum+meal.totals.kcal, 0);
  return `<section class="bonus-snacks card stack" tabindex="-1">
    <div class="between"><h3>Дополнения без готовки</h3>
      ${extras.length ? `<b>+${fmt(kcal,0)} ккал</b>` : ""}</div>
    <p class="hint">${extras.length ? "Уже учтены в итоге за день. Нажмите на название, чтобы посмотреть порцию." :
      "Сейчас в меню только выбранные приёмы пищи."}</p>
    ${extras.map((meal,i)=>`<button type="button" class="bonus-item" data-extra="${i}" aria-haspopup="dialog">
      <span>${e(meal.name)}<small>${meal.label === "Дополнительное блюдо" ? "Блюдо" : "Перекус"} · ${fmt(meal.ingredients.reduce((s,r)=>s+r.grams,0),0)} г · ${fmt(meal.totals.kcal,0)} ккал</small></span>
      <span aria-hidden="true">→</span></button>`).join("")}
    ${accepted === null ? `<div class="actions">
      ${extras.length && snackCount>1 ? btn("more-snacks","Другой вариант","outline small") : ""}
      ${btn("toggle-snacks",extras.length ? "Убрать" : "Вернуть дополнения","soft small")}
      ${extras.length && snackCount>1 ? `<small>${snackIndex+1} из ${snackCount}</small>` : ""}
    </div>` : ""}
  </section>`;
}

function resultMarkup(result) {
  const plan = result.menu.planning || {};
  const mealsHtml = `<div class="meal-grid">${result.menu.meals.map((meal,i) => `
    <article class="menu-meal" data-meal="${e(meal.key)}">
      <h3><button class="open-recipe" type="button" aria-haspopup="dialog" data-recipe="${i}" aria-label="Открыть рецепт — ${e(meal.name)}">
        ${Number.isInteger(meal.photo) ? `<span class="meal-cover">${dishPhoto(meal.photo)}</span>` :
          `<span class="meal-cover meal-symbol" aria-hidden="true">${meal.name.startsWith("Сэндвич") ? "🥪" : meal.name.startsWith("Пита") ? "🥙" : "🍽️"}</span>`}
        <span class="meal-label">${e(meal.label)}</span>
        <span class="meal-title">${e(meal.name)}</span>
        ${meal.sideId ? `<span class="meal-side">＋ ${e(meal.ingredients.find(row=>row.foodId===meal.sideId).name)} · без готовки</span>` : ""}
        <span class="between"><b>${fmt(meal.ingredients.reduce((s,r)=>s+r.grams,0),0)} г · ${fmt(meal.totals.kcal, 0)} ккал</b><span>Рецепт →</span></span>
      </button></h3>
      ${result.accepted === null ? `<button class="btn small swap-meal" type="button" data-replace="${e(meal.key)}" aria-label="Заменить блюдо — ${e(meal.name)}">↻ Заменить</button>` : ""}
    </article>`).join("")}</div>`;
  const totals = result.totals;
  const difference = Math.round(totals.kcal - result.targets.kcal);
  const energyNote = difference === 0 ? "Калорийность совпадает с целью." :
    `На ${fmt(Math.abs(difference),0)} ккал ${difference < 0 ? "меньше" : "больше"} цели в ${fmt(result.targets.kcal,0)} ккал.`;
  let actionHtml = "";
  if (result.accepted === null) {
    actionHtml = `<div class="actions"><button class="btn primary" id="menu-accept">Подходит, принять меню</button><button class="btn outline" id="menu-reject">Не подходит</button></div>`;
  } else if (result.accepted === true && result.rating === null) {
    actionHtml = `<form id="menu-rating" class="card stack"><h3>Оцените предложенное меню</h3><label>Оценка<select name="rating" required><option value="">Выберите оценку</option><option value="5">5 — Отлично</option><option value="4">4 — Хорошо</option><option value="3">3 — Нормально</option><option value="2">2 — Плохо</option><option value="1">1 — Очень плохо</option></select></label><label>Комментарий (необязательно)<textarea name="comment" maxlength="500" rows="2" placeholder="Что понравилось или что стоит улучшить?"></textarea></label>${errors}${submit("Отправить оценку")}</form>`;
  } else {
    actionHtml = `<p class="hint">${result.accepted ? `Спасибо! Ваша оценка: ${result.rating}/5.` : "Отказ от меню сохранён. Можно сформировать другой вариант."}</p>`;
  }
  const savedRecipes = result.accepted === true && result.savedRecipes?.length
    ? `<div class="card stack"><h3>Блюда сохранены</h3><p class="muted">Теперь их можно добавить в дневник из раздела «Мои блюда».</p><small>${result.savedRecipes.map((recipe) => e(recipe.name)).join(" · ")}</small><div class="actions">${link(entryPath("/foods?tab=recipes"), "Открыть Мои блюда", "outline small")}</div></div>`
    : "";
  const reason = result.menu.fallback === "quota" ? "Лимит ИИ исчерпан. " : "";
  const mode = result.menu.local ? reason + "Меню подобрано по каталогу без ИИ. Свободный текст и напитки не учтены." :
    "Основные блюда предложил ИИ. Nutrio проверил порции и пересчитал КБЖУ.";
  const close = Math.abs(totals.kcal-result.targets.kcal) <= result.targets.kcal*0.02;
  const macrosClose = keys.slice(1).every(k=>Math.abs(totals[k]-result.targets[k]) <= result.targets[k]*0.15);
  const note = close ? "Калорийность в пределах ±2% от цели." :
    difference < 0 && result.menu.snackIndex !== -1 ? "Для более точного подбора попробуйте добавить приём пищи." :
    "Калорийность отличается от цели более чем на 2%.";
  return `<section class="stack" id="menu-result">
    <div class="between"><div><h2>Ваше меню на день</h2>
      <p class="muted">${plan.days?.length ? ds(plan.days[0]) + " · " : ""}КБЖУ на одного человека.</p></div>
      <span class="pill ${close ? "success" : "warning"}">${close ? "В пределах цели по ккал" : "Есть отклонение по ккал"}</span>
    </div>
    <div class="grid menu-totals">${keys.map((k,i)=>`<div><strong>${fmt(totals[k],i ? 1 : 0)}</strong>
      <small>${["ккал","Белки, г","Жиры, г","Углеводы, г"][i]}</small></div>`).join("")}</div>
    <p class="hint" aria-live="polite">${energyNote} ${note} ${macrosClose ? "БЖУ в пределах ±15%." : "Есть отклонение по БЖУ больше 15%."}</p>
    <p class="plan-note">${mode}</p><p class="hint">Проверьте состав блюд, особенно при аллергии.</p>
    ${mealsHtml}${snackMarkup(result)}${savedRecipes}${actionHtml}
    <div class="actions">${btn("menu-again", "Составить другое меню", "outline")}</div></section>`;
}

function bindResult(result) {
  const plan = result.menu.planning || {};
  $$(".open-recipe").forEach(button => {
    button.onclick = () => openRecipe(result.menu.meals[button.dataset.recipe], {
      target: result.targets.kcal, count: (plan.adults || 1) + (plan.children || 0),
    });
  });
  $$("[data-replace]").forEach(button => button.onclick = async () => {
    const key = button.dataset.replace;
    const buttons = $$("#menu-result button");
    buttons.forEach(b => b.disabled = true);
    button.textContent = "Ищем замену…";
    try {
      const job = await api("/api/menu/generate", {requestId:id(),sourceId:result.id,replace:key});
      const updated = await poll(job.id);
      $("#menu-result-wrap").innerHTML = resultMarkup(updated);
      bindResult(updated);
      const meal = $$(".menu-meal").find(el=>el.dataset.meal===key);
      $(".swap-meal", meal).focus({preventScroll:true});
      meal.scrollIntoView({block:"center"});
      meal.classList.add("replaced");
      toast("Блюдо заменено. КБЖУ за день пересчитаны.");
    } catch (error) {
      toast(error.message);
    } finally {
      buttons.forEach(b => b.disabled = false);
      button.textContent = "↻ Заменить";
    }
  });
  $$("[data-extra]").forEach(b=>b.onclick=()=>openRecipe(result.menu.extras[b.dataset.extra], {
    target:result.targets.kcal, count:(plan.adults || 1) + (plan.children || 0)
  }));
  async function changeSnacks(index) {
    const buttons = $$("#menu-result button");
    buttons.forEach(b=>b.disabled=true);
    try {
      const updated = await api(`/api/menu/${result.id}/feedback`, {action:"snacks",index});
      $("#menu-result-wrap").innerHTML = resultMarkup(updated);
      bindResult(updated);
      $(".bonus-snacks").focus({preventScroll:true});
      $(".bonus-snacks").scrollIntoView({block:"center"});
      toast("Итого за день — " + fmt(updated.totals.kcal,0) + " ккал");
    } catch (error) {
      toast(error.message);
    } finally {
      buttons.forEach(b=>b.disabled=false);
    }
  }
  if ($("#more-snacks")) $("#more-snacks").onclick=()=>changeSnacks((result.menu.snackIndex+1)%result.menu.snackCount);
  if ($("#toggle-snacks")) $("#toggle-snacks").onclick=()=>changeSnacks(result.menu.extras.length ? -1 : 0);
  const sendDecision = async (action) => {
    const updated = await api(`/api/menu/${result.id}/feedback`, { action });
    $("#menu-result-wrap").innerHTML = resultMarkup(updated);
    bindResult(updated);
  };
  if ($("#menu-accept")) $("#menu-accept").onclick = () => sendDecision("accept");
  if ($("#menu-reject")) $("#menu-reject").onclick = () => sendDecision("reject");
  if ($("#menu-rating")) formSubmit($("#menu-rating"), async (d) => {
    const updated = await api(`/api/menu/${result.id}/feedback`, { action: "rate", rating: d.rating, comment: d.comment });
    $("#menu-result-wrap").innerHTML = resultMarkup(updated);
    bindResult(updated);
  });
  if ($("#menu-again")) $("#menu-again").onclick = () => planner();
}


async function showJob(jobId) {
  const box = $("#menu-result-wrap");
  const form = $("#menu-form");
  form.hidden = true;
  const phrases = [
    "Проверяем холодильник…",
    "Смотрим состав блюд…",
    "Ищем кастрюли и сковородки…",
    "Считаем калории и БЖУ…",
    "Сервируем тарелки…",
  ];
  box.innerHTML = `<section class="card stack waiting" role="status"><h2>Собираем ваше меню</h2>
    <div class="cooking-emoji" aria-hidden="true">🍳</div>
    <progress aria-label="Подбор блюд"></progress>
    <p class="hint" id="cooking-phrase" aria-live="polite">${phrases[0]}</p></section>`;
  let phraseIndex = 0;
  const phraseTimer = setInterval(() => {
    phraseIndex = (phraseIndex + 1) % phrases.length;
    const el = $("#cooking-phrase");
    if (el) el.textContent = phrases[phraseIndex];
  }, 2200);
  window.scrollTo(0,0);
  try {
    const result = await poll(jobId);
    clearInterval(phraseTimer);
    box.innerHTML = resultMarkup(result);
    bindResult(result);
    $(".planner .between small").textContent = "Меню готово";
    $(".planner > progress").value = steps.length;
  } catch (err) {
    clearInterval(phraseTimer);
    form.hidden = false;
    box.replaceChildren();
    $(".error",form).textContent = err.message;
    $(".error",form).scrollIntoView({block:"center"});
  }
}

async function poll(jobId) {
  const until = Date.now() + 360000;
  while (Date.now() < until) {
    const result = await api("/api/menu/" + jobId);
    if (result.status === "failed") throw Error(result.error || "Попробуйте ещё раз.");
    if (result.status === "completed") return result;
    await new Promise(resolve=>setTimeout(resolve,1500));
  }
  throw Error("Подбор ещё идёт. Откройте последнее меню позже.");
}
