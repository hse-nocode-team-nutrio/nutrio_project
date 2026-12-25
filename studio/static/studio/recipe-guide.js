import { $, $$, e, fmt, modal } from "./ui.js";
import { dishPhoto } from "./dish-cards.js";

// Indexed by the same dish IDs as the menu photos. Videos are variants,
// never a source of ingredients, amounts or nutrition for the user's meal.
const guides = {
  1: ["7PXEpMS31Kc", "Сварите овсянку на воде до мягкости. Взвесьте готовую кашу.", "Нарежьте банан кружочками, выложите на кашу с голубикой. Посыпьте рублеными орехами."],
  3: ["0yyLJXpMlDo", "Подрумяньте хлеб на сухой сковороде. Разомните мякоть авокадо вилкой.", "Распределите авокадо по тосту и выложите сверху ломтики помидора."],
  10: ["WgHjxqXDX-Y", "Очистите манго, киви и банан. Нарежьте фрукты кусочками, клубнику разделите на четвертинки.", "Аккуратно перемешайте в миске и сразу подавайте."],
  12: ["Ws1i8i5ALrY", "Варите бурый рис. В конце добавьте мелкие соцветия брокколи и доведите до готовности под крышкой.", "Разделите запечённого лосося на порции, подайте с рисом и брокколи."],
  13: ["_KvROcEUP4c", "Сварите рис с нарезанной кубиками морковью. Нарежьте запечённую куриную грудку ломтиками.", "Добавьте масло в готовый рис с морковью, выложите курицу сверху."],
  14: ["MJfPpOZ6x6A", "Сварите макароны, оставьте немного воды от варки. Нарежьте помидоры.", "Прогрейте помидоры с маслом на сковороде до мягкости. Добавьте пасту, немного воды и листья базилика."],
  17: ["A5fjm_1C0wo", "Сварите гречку. Нарежьте шампиньоны пластинками и обжарьте в масле до готовности.", "Добавьте гречку к грибам, перемешайте и прогрейте вместе."],
  19: ["Zv2-eO33z0I", "Отварите рис. Нарежьте тофу кубиками и подрумяньте на сухой антипригарной сковороде.", "Разложите на рисе тофу, нарезанный огурец и ломтики авокадо."],
  20: ["K1ge8rZxnhY", "Сварите киноа и дайте ей остыть. Нарежьте авокадо, порвите листья салата.", "Соедините с готовыми очищенными креветками и аккуратно перемешайте."],
  24: ["j1k2fD1ahgY", "Сварите пшено на воде. Нарежьте яблоко небольшими кубиками.", "Вмешайте яблоко в горячую кашу, оставьте под крышкой на пару минут. Посыпьте семенами тыквы."],
  25: ["PIc9MzEkN1k", "Подсушите хлеб. Очистите сваренные вкрутую яйца и нарежьте дольками.", "Разомните авокадо на тосте, подайте с яйцами и ломтиками огурца."],
  26: ["DiIW77qR-wU", "Переложите творог в миску. Разомните половину банана и смешайте с творогом.", "Нарежьте оставшийся банан кружочками и выложите сверху вместе с малиной."],
  27: ["JKnOVnxNaMA", "Нарежьте помидоры и отварную морковь. Потушите помидоры с маслом до мягкости.", "Добавьте готовый нут и морковь, перемешайте и прогрейте."],
  28: ["rH-J_iJAz0k", "Сварите рис. Возьмите готовую отварную чечевицу и нарежьте сладкий перец полосками.", "Соедините всё в сковороде с маслом и прогрейте, осторожно перемешивая."],
  29: ["-2T6j4S9wbA", "Варите гречку. В конце добавьте мелкие соцветия брокколи и доведите до готовности под крышкой.", "Нарежьте запечённую индейку поперёк волокон. Подайте с гречкой и брокколи, заправьте маслом."],
  30: [null, "Отварите перловку до мягкости. Нарежьте варёную морковь кубиками.", "Добавьте к перловке готовую фасоль и морковь, заправьте маслом и прогрейте."],
  31: [null, "Разрежьте грушу, удалите сердцевину и нарежьте дольками.", "Крупно порубите миндаль и посыпьте дольки груши."],
  32: ["3kzR9ZGp_Aw", "Выложите йогурт в миску. Промойте и обсушите голубику.", "Добавьте ягоды и посыпьте семенами тыквы перед подачей."],
  33: ["S21qvMfs_d0", "Сварите картофель в кожуре, очистите и разрежьте на дольки.", "Выложите рядом запечённую треску и нарезанный огурец. Полейте картофель маслом."],
  34: [null, "Сварите киноа и отдельно отварите брокколи. Разделите капусту на небольшие соцветия.", "Нарежьте авокадо и помидор. Добавьте их к киноа и брокколи, аккуратно перемешайте."],
  35: ["BoQ5qhXFZA0", "Сварите пасту. Слейте воду и в той же кастрюле прогрейте нарезанные помидоры с пастой.", "Нарежьте запечённую куриную грудку и перемешайте с остальными ингредиентами."],
};

const external = (url, label) =>
  `<a class="btn outline small" href="${e(url)}" target="_blank" rel="noopener noreferrer">${e(label)} ↗</a>`;

function sources(name, video) {
  const query = encodeURIComponent(name + " рецепт");
  return `<section class="recipe-sources stack">
    <h3>Другие варианты приготовления</h3>
    <p>В видео и сторонних рецептах состав и пропорции могут отличаться. Для КБЖУ из меню используйте граммовки Nutrio. Проверьте ингредиенты с учётом своих ограничений.</p>
    <div class="actions">
      ${video ? external("https://www.youtube.com/watch?v=" + video, "Смотреть на YouTube")
        : external("https://www.youtube.com/results?search_query=" + query + "%20%23shorts", "Найти Shorts")}
      ${external("https://www.google.com/search?q=site%3Ainstagram.com%2Freel%2F%20" + query, "Найти Reels")}
      ${external("https://ya.ru/search/?text=" + query, "Найти рецепт")}
    </div>
  </section>`;
}

function breakdown(meal) {
  const values = totals => ["kcal","protein","fat","carbs"].map(key =>
    `<td>${fmt(totals[key])}</td>`).join("");
  return `<details class="recipe-breakdown">
    <summary>Как рассчитаны КБЖУ на 1 порцию</summary>
    <table>
      <thead><tr><th>Ингредиент</th><th>ккал</th><th>Б, г</th><th>Ж, г</th><th>У, г</th></tr></thead>
      <tbody>${meal.ingredients.map(item => `<tr>
        <th scope="row">${e(item.name)}<small>${fmt(item.grams,2)} г</small></th>
        ${values(item.totals)}</tr>`).join("")}</tbody>
      <tfoot><tr><th scope="row">Всего</th>${values(meal.totals)}</tr></tfoot>
    </table>
    <p class="hint">Для каждого продукта берём значения из каталога на 100 г, умножаем на вес в граммах и делим на 100. Округляем после сложения.</p>
  </details>`;
}

export function openRecipe(meal, {count=1, target}={}) {
  const [video, ...instructions] = guides[meal.photo] || [];
  const steps = meal.steps?.length ? meal.steps : instructions;
  const share = target > 0 ? Math.round(meal.totals.kcal / target * 100) : null;
  const dialog = modal(meal.name, `
    <div class="recipe-info">
      ${Number.isInteger(meal.photo) ? dishPhoto(meal.photo) : ""}
      <div><small>${e(meal.label)} · на 1 порцию</small>
        <strong>${fmt(meal.totals.kcal,0)} ккал</strong>
        <p>Б ${fmt(meal.totals.protein)} г · Ж ${fmt(meal.totals.fat)} г · У ${fmt(meal.totals.carbs)} г</p>
        ${share !== null ? `<small>${share}% от цели на день</small>` : ""}
      </div>
    </div>
    ${meal.ingredients.every(item => item.totals) ? breakdown(meal) : ""}
    <div class="between"><h3>Ингредиенты</h3>
      <div class="counter"><div>
        <button type="button" aria-label="Уменьшить число порций">−</button>
        <output aria-live="polite"></output>
        <button type="button" aria-label="Увеличить число порций">+</button>
      </div></div>
    </div>
    <p class="hint" data-batch></p>
    <dl class="recipe-amounts">${meal.ingredients.map(item =>
      `<div><dt>${e(item.name)}${meal.sideId === item.foodId ? '<br><small class="muted">Подайте отдельно · без готовки</small>' : ""}</dt><dd></dd></div>`).join("")}</dl>
    <p class="hint">В списке — вес продукта в состоянии из его названия: например, сухого, сырого или отварного. КБЖУ рассчитаны по этому списку. В шагах ИИ-рецепта отдельно указан ориентировочный вес сухого/сырого продукта для готовки на 1 порцию.</p>
    ${steps.length ? `<section><h3>Приготовление</h3>
      <ol class="recipe-steps">${steps.map(step=>`<li>${e(step)}</li>`).join("")}</ol></section>` : ""}
    ${sources(meal.name, video)}
    <button class="btn primary" type="button" data-return>Закрыть</button>`);
  const [minus, plus] = $$(".counter button", dialog);
  const grams = meal.ingredients.reduce((sum, item) => sum + item.grams, 0);
  function update() {
    minus.disabled = count <= 1;
    plus.disabled = count >= 24;
    $("output", dialog).textContent = count + " порц.";
    $("[data-batch]", dialog).textContent =
      `На ${count} порц. — ${fmt(grams * count, 2)} г ингредиентов · ${fmt(meal.totals.kcal * count, 0)} ккал`;
    $$(".recipe-amounts dd", dialog).forEach((el, i) => {
      el.textContent = fmt(meal.ingredients[i].grams * count, 2) + " г";
    });
  }
  minus.onclick = () => { count--; update(); };
  plus.onclick = () => { count++; update(); };
  $("[data-return]", dialog).onclick = () => dialog.close();
  dialog.scrollTop = 0;
  update();
}
