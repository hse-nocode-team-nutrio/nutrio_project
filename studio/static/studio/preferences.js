import { $, $$, api, e, toast, allergens } from "./ui.js";

// These are preference labels only. They are never used as nutritional data.
const dishes = {
  "Завтраки": [
    "Сырники", "Омлет", "Овсянка", "Яичница", "Блины", "Оладьи", "Вафли",
    "Творожная запеканка", "Шакшука", "Гранола", "Мюсли", "Рисовая каша",
    "Манная каша", "Пшённая каша", "Тост с авокадо", "Бутерброд с сыром",
  ],
  "Супы": [
    "Борщ", "Куриный суп", "Щи", "Солянка", "Харчо", "Окрошка", "Уха",
    "Гороховый суп", "Тыквенный суп-пюре", "Грибной крем-суп", "Том-ям",
    "Рамен", "Фо бо", "Рассольник", "Чечевичный суп", "Лагман",
  ],
  "Салаты и закуски": [
    "Цезарь с курицей", "Греческий салат", "Оливье", "Винегрет", "Хумус",
    "Овощной салат", "Крабовый салат", "Сельдь под шубой", "Салат с тунцом",
    "Цезарь с креветками", "Капрезе", "Салат из капусты", "Брускетта", "Поке",
  ],
  "Горячие блюда": [
    "Плов", "Пельмени", "Паста карбонара", "Курица с рисом", "Гречка с грибами",
    "Лазанья", "Спагетти болоньезе", "Вареники", "Манты", "Хинкали", "Голубцы",
    "Фаршированный перец", "Ризотто", "Жаркое", "Бефстроганов", "Гуляш",
    "Котлеты", "Тефтели", "Шашлык", "Стейк", "Курица карри", "Запечённая рыба",
    "Куриные крылышки", "Куриная грудка", "Рыбные котлеты", "Овощное рагу",
    "Лапша вок", "Удон с курицей", "Паста с морепродуктами", "Макароны с сыром",
  ],
  "Гарниры": [
    "Гречка", "Рис", "Макароны", "Картофельное пюре", "Жареная картошка",
    "Запечённый картофель", "Овощи на гриле", "Булгур", "Кускус", "Тушёная капуста",
  ],
  "Перекусы и уличная еда": [
    "Пицца", "Роллы", "Суши", "Шаурма", "Бургер", "Сэндвич", "Хот-дог",
    "Буррито", "Тако", "Наггетсы", "Картофель фри", "Фалафель", "Хачапури",
    "Чебуреки", "Самса", "Пирожки", "Орехи", "Чипсы", "Попкорн", "Протеиновый батончик",
  ],
  "Сладкое и напитки": [
    "Чизкейк", "Мороженое", "Медовик", "Тирамису", "Наполеон", "Шарлотка",
    "Брауни", "Шоколад", "Печенье", "Эклер", "Круассан", "Фруктовый салат",
    "Капучино", "Латте", "Американо", "Какао", "Чёрный чай", "Смузи",
    "Молочный коктейль", "Лимонад", "Морс", "Компот", "Кефир",
  ],
};
const ingredients = [
  "Оливки", "Грибы", "Лук", "Рыба", "Кинза", "Печень", "Баклажаны", "Морепродукты",
  "Брокколи", "Чеснок", "Сельдерей", "Перец", "Укроп", "Тыква", "Кабачки", "Томаты",
  "Огурцы", "Свёкла", "Капуста", "Авокадо", "Морковь", "Картофель", "Кукуруза",
  "Фасоль", "Горох", "Чечевица", "Курица", "Говядина", "Свинина", "Баранина",
  "Индейка", "Креветки", "Сыр", "Молоко", "Творог", "Сметана", "Йогурт", "Яйца",
];
const aliases = {
  "Оливки": "маслины",
  "Томаты": "помидоры",
  "Картофель": "картошка",
  "Овсянка": "овсяная каша",
  "Блины": "блинчики",
  "Шаурма": "шаверма",
  "Цезарь с курицей": "салат курица",
  "Цезарь с креветками": "салат креветки",
  "Оливье": "салат",
  "Спагетти болоньезе": "паста",
  "Картофельное пюре": "картошка толченка",
  "Сэндвич": "сэндвич сандвич бутерброд",
  "Том-ям": "томям том ям",
};
const normalize = value => value.trim().toLowerCase().replaceAll("ё", "е").replace(/\s+/g, " ");
const avoid = {
  "Рыба":"🐟", "Морепродукты":"🦐", "Индейка":"🦃", "Свинина":"🐷", "Красное мясо":"🥩",
  "Печень":"🍗", "Творог":"🥣", "Бобовые":"🫘", "Грибы":"🍄", "Болгарский перец":"🫑",
  "Свежие помидоры":"🍅", "Тыква":"🎃", "Брокколи":"🥦", "Киноа и булгур":"🍚", "Лук":"🧅",
  "Чеснок":"🧄", "Оливки":"🫒", "Баклажаны":"🍆", "Кинза":"🌿", "Сельдерей":"🥬",
  "Острое":"🌶️", "Сахар":"🍬", "Кофеин":"☕",
};

const labels = {
  likes: "Люблю",
  dislikes: "Не люблю",
  nevers: "Предпочитаю не есть",
  include: "Добавить в меню",
  exclude: "Исключить в этом меню",
  allergens: "Аллергии и ограничения",
};

export function pickerMarkup(key) {
  return `<section class="pref stack" id="${key}" data-pref="${key}">
    <div class="between"><h3>${labels[key]}</h3><span class="tag" role="status"></span></div>
    <div class="chips pref-picked" hidden></div>
    <div class="form-grid">
      <label>Блюдо или продукт<input type="search" autocomplete="off" maxlength="120" placeholder="Введите название" enterkeyhint="done"></label>
      <label>Категория<select><option value="">Все категории</option></select></label>
    </div>
    <button class="btn soft pref-add" type="button" hidden></button>
    <p class="hint" role="status"></p>
    <div class="chips pref-options"></div>
    <div class="between">
      <button class="btn outline small pref-prev" type="button" hidden>Ранее</button>
      <button class="btn outline small pref-more" type="button" hidden>Ещё варианты</button>
    </div>
  </section>`;
}

export function bindPickers(answers) {
  const entries = new Map();
  function add(name, category, extra = "") {
    const key = normalize(name);
    if (!entries.has(key)) entries.set(key, { name, categories: new Set(), text: key });
    const item = entries.get(key);
    item.categories.add(category);
    if (extra) item.text += " " + normalize(extra);
  }
  // Alternate categories so the first screen offers a mix of dishes.
  const groups = Object.entries(dishes);
  for (let i = 0; i < Math.max(...groups.map(([, names]) => names.length)); i++)
    for (const [category, names] of groups)
      if (names[i]) add(names[i], category, aliases[names[i]]);

  for (const name of [...ingredients, ...Object.keys(avoid)]) add(name, "Основные продукты", aliases[name]);
  for (const name of [...allergens, "Глютен", "Лактоза", "Морепродукты"]) add(name, "Аллергены и ограничения");

  const selections = {};
  for (const key of Object.keys(labels))
    selections[key] = new Map((answers[key] || []).map(name => [normalize(name), name]));

  const views = $$(".pref[data-pref]").map(container => {
    const key = container.dataset.pref;
    const other = key === "likes" ? "dislikes" : key === "dislikes" ? "likes" : null;
    const selected = selections[key], excluded = other ? selections[other] : new Map();
    const input = $("input", container), category = $("select", container);
    const picked = $(".pref-picked", container), options = $(".pref-options", container);
    const own = $(".pref-add", container), more = $(".pref-more", container);
    const hint = $(".hint", container);
    const grid = $(".avoid-grid",container);
    const tiles = $$("[name=avoid]",container);
    for (const box of tiles) box.onchange = () => {
      choose(box.value, !box.checked);
      box.checked = selected.has(normalize(box.value));
    };
    const previous = $(".pref-prev", container);
    const size = 8;
    let offset = 0;

    function draw() {
      $(".tag", container).textContent = "Выбрано " + selected.size;
      picked.hidden = !selected.size;
      picked.innerHTML = [...selected.values()].map(name =>
        `<button class="chip" type="button" data-remove="${e(name)}" aria-label="Убрать ${e(name)}">${e(name)} ×</button>`
      ).join("");
      const query = normalize(input.value);
      if (grid) {
        grid.hidden = Boolean(query || category.value);
        for (const box of tiles) {
          const id = normalize(box.value);
          box.checked = selected.has(id);
          box.parentElement.hidden = excluded.has(id);
        }
      }
      const words = query.split(" ");
      const results = [...entries].filter(([id, item]) =>
        !excluded.has(id) && (!category.value || item.categories.has(category.value))
        && words.every(word => item.text.includes(word)));
      if (query) {
        const rank = id => id === query ? 0 : id.startsWith(query) ? 1 : 2;
        results.sort(([a], [b]) => rank(a) - rank(b));
      }
      if (offset >= results.length) offset = 0;
      // При выбранной категории без поиска можно выбрать категорию целиком.
      const wholeCategory = !query && category.value;
      own.hidden = wholeCategory
        ? selected.has(normalize(category.value)) || excluded.has(normalize(category.value))
        : !query || selected.has(query) || excluded.has(query) || results[0]?.[0] === query;
      own.textContent = wholeCategory
        ? "＋ Вся категория «" + category.value + "»"
        : "＋ Добавить «" + (entries.get(query)?.name || input.value.trim()) + "»";
      if (grid && !grid.hidden) {
        hint.hidden = options.hidden = more.parentElement.hidden = true;
        return;
      }
      hint.hidden = false;
      hint.textContent = excluded.has(query) ? `Уже в списке «${labels[other]}»`
        : selected.has(query) ? "Уже выбрано"
        : !results.length ? "Совпадений нет. Можно добавить своё название."
        : query || category.value || offset ? `${offset + 1}–${Math.min(offset + size, results.length)} из ${results.length}`
        : "Быстрый выбор";
      options.hidden = !results.length;
      options.innerHTML = results.slice(offset, offset + size).map(([id, { name }]) =>
        `<button class="btn selectable small" type="button" data-pick="${e(name)}" aria-pressed="${selected.has(id)}">${e(name)}</button>`
      ).join("");
      previous.hidden = !offset;
      more.hidden = offset + size >= results.length;
      more.parentElement.hidden = more.hidden && previous.hidden;
    }
    function choose(name, remove = false) {
      const id = normalize(name);
      if (!id || excluded.has(id)) return;
      if (remove) selected.delete(id);
      else {
        if (selected.size >= 100) return toast("Можно выбрать до 100 названий.");
        selected.set(id, entries.get(id)?.name || name.trim());
        if (input.value) offset = 0;
        input.value = "";
      }
      views.forEach(view => view.draw());
    }
    picked.onclick = ev => {
      const name = ev.target.dataset.remove;
      if (name) choose(name, true);
    };
    options.onclick = ev => {
      const name = ev.target.dataset.pick;
      if (!name) return;
      choose(name, selected.has(normalize(name)));
      $$("[data-pick]", options).find(b => b.dataset.pick === name)?.focus({ preventScroll: true });
    };
    own.onclick = () => {
      const value = input.value.trim() || category.value;
      if (value && !selected.has(normalize(value))) choose(value);
      input.focus();
    };
    input.onkeydown = ev => {
      if (ev.key === "Enter" && !ev.isComposing) {
        ev.preventDefault();
        own.click();
      }
    };
    category.onchange = input.oninput = () => { offset = 0; draw(); };
    previous.onclick = () => { offset -= size; draw(); };
    more.onclick = () => { offset += size; draw(); };
    return { draw, category };
  });
  function refresh() {
    const categories = new Set([...entries.values()].flatMap(item => [...item.categories]));
    for (const { draw, category } of views) {
      const value = category.value;
      category.length = 1;
      for (const name of categories) category.add(new Option(name, name));
      category.value = value;
      draw();
    }
  }
  refresh();
  api("/api/foods?filter=preferences").then(({ foods, recipes }) => {
    for (const name of recipes) add(name, "Мои блюда");
    for (const food of foods) add(food.name, food.category || "Другие продукты", food.aliases || "");
    refresh();
  }).catch(() => toast("Каталог не загрузился. Можно добавить своё название."));
  return key => [...selections[key].values()];
}
