import {
  $,
  $$,
  root,
  e,
  api,
  head,
  field,
  errors,
  submit,
  formSubmit,
  select,
  fmt,
  today,
  shift,
  ds,
} from "./ui.js";

const eventLabels = {
  registration_completed: "Регистрация завершена",
  onboarding_started: "Анкета начата",
  onboarding_completed: "Анкета завершена",
  nutrition_target_calculated: "Цели КБЖУ рассчитаны",
  food_log_started: "Добавление записи начато",
  food_log_saved: "Запись дневника сохранена",
  food_log_updated: "Запись дневника изменена",
  food_log_deleted: "Запись дневника удалена",
  diary_reopened: "Дневник открыт повторно",
  ingredient_added: "Ингредиент добавлен",
  recipe_created: "Рецепт создан",
  recipe_saved: "Рецепт сохранён",
  photo_analysis_started: "Фотоанализ начат",
  photo_analysis_completed: "Фотоанализ завершён",
  photo_analysis_failed: "Ошибка фотоанализа",
  agent_message_sent: "Сообщение помощнику отправлено",
  agent_response_received: "Ответ помощника получен",
  menu_generation_started: "Генерация меню начата",
  menu_generation_completed: "Меню успешно сгенерировано",
  menu_generation_failed: "Ошибка генерации меню",
  menu_accepted: "Меню принято",
  menu_rejected: "Меню отклонено",
  menu_rated: "Меню оценено",
  agent_popup_shown: "Подсказка показана",
  agent_popup_clicked: "Ответ на подсказку",
  agent_popup_dismissed: "Подсказка закрыта",
  agent_disabled: "Помощник отключён",
  save_failed: "Ошибка сохранения формы",
};

const featureInfo = {
  diary: ["Дневник", "Сохранили хотя бы одну запись"],
  recipes: ["Рецепты", "Создали хотя бы один рецепт"],
  photo: ["Фотоанализ", "Запустили хотя бы один анализ"],
  chat: ["ИИ-помощник", "Отправили хотя бы одно сообщение"],
  menu: ["Генератор меню", "Получили хотя бы одно корректное меню"],
};

const pct = (value) => (value == null ? "—" : `${fmt(value)}%`);

function comparison(key, current, previous) {
  const difference = current[key] - previous[key];
  if (!difference) return '<small class="admin-delta">Без изменений к прошлому периоду</small>';
  const sign = difference > 0 ? "+" : "−";
  return `<small class="admin-delta ${difference > 0 ? "up" : "down"}">${sign}${fmt(Math.abs(difference))} к прошлому периоду</small>`;
}

function kpi(key, label, note, current, previous) {
  return `<article class="admin-kpi"><span>${e(label)}</span><b>${fmt(current[key])}</b><small>${e(note)}</small>${comparison(key, current, previous)}</article>`;
}

function trendChart(daily, key, label) {
  const values = daily.map((row) => row[key]);
  if (!values.some((value) => value > 0)) {
    return `<div class="admin-empty">За выбранный период нет данных для показателя «${e(label)}».</div>`;
  }
  const width = 760;
  const height = 250;
  const pad = { left: 46, right: 18, top: 20, bottom: 38 };
  const innerWidth = width - pad.left - pad.right;
  const innerHeight = height - pad.top - pad.bottom;
  const maxValue = Math.max(...values, 1);
  const roundedMax = Math.max(4, Math.ceil(maxValue / 4) * 4);
  const x = (index) => pad.left + (index * innerWidth) / Math.max(daily.length - 1, 1);
  const y = (value) => pad.top + innerHeight - (value / roundedMax) * innerHeight;
  const points = values.map((value, index) => `${x(index)},${y(value)}`).join(" ");
  const last = values.length - 1;
  const grid = Array.from({ length: 5 }, (_, index) => {
    const value = (roundedMax / 4) * index;
    const top = y(value);
    return `<line x1="${pad.left}" y1="${top}" x2="${width - pad.right}" y2="${top}" class="admin-gridline"></line><text x="${pad.left - 9}" y="${top + 4}" text-anchor="end">${e(fmt(value))}</text>`;
  }).join("");
  const labelIndexes = [...new Set([0, Math.round(last * 0.25), Math.round(last * 0.5), Math.round(last * 0.75), last])];
  const xLabels = labelIndexes.map((index) => `<text x="${x(index)}" y="${height - 10}" text-anchor="${index === 0 ? "start" : index === last ? "end" : "middle"}">${e(ds(daily[index].day, { day: "numeric", month: "short" }))}</text>`).join("");
  const peak = Math.max(...values);
  const peakDay = daily[values.indexOf(peak)].day;
  return `<svg viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="trend-title trend-description" focusable="false"><title id="trend-title">${e(label)} по дням</title><desc id="trend-description">Максимум ${fmt(peak)} — ${e(ds(peakDay))}. Данные также доступны в таблице ниже.</desc>${grid}<polyline points="${points}" class="admin-trend-line"></polyline><circle cx="${x(last)}" cy="${y(values[last])}" r="5" class="admin-trend-point"></circle>${xLabels}</svg><p class="admin-chart-caption">Пик: <b>${fmt(peak)}</b> · ${e(ds(peakDay))}</p>`;
}

function adoptionDetails(key, metrics) {
  if (key === "diary") return `Сохранений: ${fmt(metrics.logs)} · на автора: ${fmt(metrics.logsPerUser)}`;
  if (key === "recipes") return `Создано: ${fmt(metrics.recipes)} · авторов: ${fmt(metrics.recipeAuthors)}`;
  if (key === "photo") return `Успешно: ${pct(metrics.photoSuccessRate)} · ошибок: ${fmt(metrics.photoErrors)}`;
  if (key === "chat") return `Сообщений: ${fmt(metrics.chats)} · с ответом: ${pct(metrics.chatResponseRate)}`;
  return `Меню: ${fmt(metrics.menuGenerated)} · принято: ${pct(metrics.menuAcceptanceRate)}`;
}

function renderReport(data) {
  const m = data.metrics;
  const previous = data.previous;
  const funnel = [
    ["registered", "Зарегистрировались", "Когорта новых пользователей периода"],
    ["onboarded", "Завершили анкету", `${pct(m.registrationConversion)} от регистраций`],
    ["firstLog", "Сделали первую запись", `${pct(m.logConversion)} от завершивших анкету`],
    ["returned", "Вернулись в другой день", `${pct(m.returnConversion)} от сделавших запись`],
  ];
  const operations = [
    ["Профили пользователей к концу периода", m.users, "Profile + User.date_joined"],
    ["Всего сохранений в дневник", m.logs, "food_log_saved"],
    ["Пользователи с записями", m.loggingUsers, "Уникальные user_id · food_log_saved"],
    ["Сохранений на пользователя с записями", m.logsPerUser, "Сохранения / пользователи с записями"],
    ["Создано рецептов", m.recipes, "recipe_created"],
    ["Авторы рецептов", m.recipeAuthors, "Уникальные user_id · recipe_created"],
    ["Запуски фотоанализа", m.photos, "photo_analysis_started"],
    ["Успешные фотоанализы", m.photoCompleted, "photo_analysis_completed"],
    ["Успешность фотоанализа", pct(m.photoSuccessRate), "Завершённые / начатые анализы"],
    ["Ошибки фотоанализа", m.photoErrors, "photo_analysis_failed"],
    ["Доля ошибок фотоанализа", pct(m.photoErrorRate), "Ошибки / начатые анализы"],
    ["Сообщения помощнику", m.chats, "agent_message_sent"],
    ["Получено ответов помощника", m.chatResponses, "agent_response_received"],
    ["Доля сообщений с ответом", pct(m.chatResponseRate), "Ответы / сообщения"],
    ["Успешные генерации меню", m.menuGenerated, "menu_generation_completed"],
    ["Принятые меню", m.menuAccepted, "menu_accepted"],
    ["Отклонённые меню", m.menuRejected, "menu_rejected"],
    ["Доля принятых меню", pct(m.menuAcceptanceRate), "Принятые / успешно сгенерированные"],
    ["Меню в пределах целевых КБЖУ", m.menuCompliant, "MenuGeneration.within_target = true"],
    ["Доля меню в пределах целевых КБЖУ", pct(m.menuComplianceRate), "Соответствующие / успешно сгенерированные"],
    ["Оценки меню", m.menuRated, "menu_rated"],
    ["Средняя оценка меню", m.menuAverageRating == null ? "—" : `${fmt(m.menuAverageRating, 2)} / 5`, "Среднее MenuGeneration.rating"],
    ["Показы подсказок", m.popupShown, "agent_popup_shown"],
    ["Ответы на подсказки", m.popupClicks, "agent_popup_clicked"],
    ["CTR подсказок", pct(m.popupRate), "Ответы / показы"],
    ["Отключения помощника", m.disabled, "agent_disabled"],
    ["Ошибки сохранения форм", m.saveFailures, "save_failed"],
    ["Всего событий", m.totalEvents, "Строки Activity за период"],
  ];

  $("#report").innerHTML = `
    <div class="admin-report-meta"><div><b>${e(ds(data.start))} — ${e(ds(data.end))}</b><span>${data.isTest ? "Учебные данные" : "Фактические данные"}</span></div><small>Рассчитано ${e(new Date(data.generatedAt).toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }))}</small></div>
    <section class="admin-kpis" aria-label="Ключевые показатели">
      ${kpi("activeUsers", "Активные пользователи", "Уникальные пользователи с событием", m, previous)}
      ${kpi("registered", "Новые регистрации", "Пользователи в когорте периода", m, previous)}
      ${kpi("averageDau", "Средний DAU", "Среднее уникальных пользователей в день", m, previous)}
      ${kpi("logs", "Записи дневника", "Сохранения за выбранный период", m, previous)}
    </section>

    <div class="admin-two-columns">
      <section class="admin-panel" aria-labelledby="funnel-title">
        <div class="admin-section-head"><div><h2 id="funnel-title">Воронка активации</h2><p>Последовательные шаги одной когорты регистраций.</p></div></div>
        <div class="admin-funnel">${funnel.map(([key, label, note]) => `<div class="admin-funnel-step"><div class="between"><span>${e(label)}</span><b>${fmt(m[key])}</b></div><progress aria-label="${e(label)}" value="${m[key]}" max="${m.registered || 1}"></progress><small>${e(note)}</small></div>`).join("")}</div>
      </section>
      <section class="admin-panel" aria-labelledby="retention-title">
        <div class="admin-section-head"><div><h2 id="retention-title">Удержание</h2><p>Возврат ровно на целевой календарный день.</p></div></div>
        <div class="admin-retention">
          <div><span>D1</span><b>${pct(m.d1Retention)}</b><small>${fmt(m.d1Returned)} из ${fmt(m.d1Eligible)} · полное окно наблюдения</small></div>
          <div><span>D7</span><b>${pct(m.d7Retention)}</b><small>${fmt(m.d7Returned)} из ${fmt(m.d7Eligible)} · полное окно наблюдения</small></div>
        </div>
        <p class="hint">В знаменателе только пользователи, за которыми можно наблюдать полный срок. Возвратом считается любое событие активности в целевой день.</p>
      </section>
    </div>

    <section class="admin-section" aria-labelledby="trend-heading">
      <div class="admin-section-head"><div><h2 id="trend-heading">Динамика по дням</h2><p>Нулевые дни включены, поэтому средний DAU и график сопоставимы.</p></div><label class="admin-chart-select">Показатель<select id="trend-metric"><option value="activeUsers">Активные пользователи</option><option value="logs">Записи дневника</option><option value="registrations">Регистрации</option></select></label></div>
      <div class="admin-chart" id="trend-chart">${trendChart(m.daily, "activeUsers", "Активные пользователи")}</div>
      <details class="admin-details"><summary>Таблица ежедневных значений</summary><div class="admin-table-wrap"><table class="admin-table"><thead><tr><th>Дата</th><th>Активные пользователи</th><th>Регистрации</th><th>Записи</th></tr></thead><tbody>${m.daily.map((row) => `<tr><td>${e(ds(row.day))}</td><td>${fmt(row.activeUsers)}</td><td>${fmt(row.registrations)}</td><td>${fmt(row.logs)}</td></tr>`).join("")}</tbody></table></div></details>
    </section>

    <section class="admin-section" aria-labelledby="adoption-title">
      <div class="admin-section-head"><div><h2 id="adoption-title">Использование функций</h2><p>Доля от всех активных пользователей периода (${fmt(m.activeUsers)}).</p></div></div>
      <div class="admin-adoption">${Object.entries(featureInfo).map(([key, [label, description]]) => `<article><span>${e(label)}</span><b>${pct(m.adoption[key].rate)}</b><strong>Пользователей: ${fmt(m.adoption[key].users)}</strong><p>${e(description)}</p><small>${e(adoptionDetails(key, m))}</small></article>`).join("")}</div>
    </section>

    <section class="admin-section" aria-labelledby="operations-title">
      <div class="admin-section-head"><div><h2 id="operations-title">Все показатели и источники</h2><p>Формулы указаны так, чтобы результат можно было перепроверить по событиям.</p></div></div>
      <div class="admin-table-wrap"><table class="admin-table admin-metrics-table"><thead><tr><th>Метрика</th><th>Значение</th><th>Источник / формула</th></tr></thead><tbody>${operations.map(([label, value, source]) => `<tr><td>${e(label)}</td><td>${typeof value === "number" ? fmt(value) : e(value)}</td><td><code>${e(source)}</code></td></tr>`).join("")}</tbody></table></div>
    </section>

    <details class="admin-details admin-events"><summary>Исходные счётчики событий <span>${fmt(m.totalEvents)}</span></summary><div class="admin-event-grid">${Object.entries(m.events).map(([key, value]) => `<div><span>${e(eventLabels[key] || key)}</span><b>${fmt(value)}</b><code>${e(key)}</code></div>`).join("") || '<p class="admin-empty">За выбранный период нет событий.</p>'}</div></details>

    <details class="admin-details"><summary>Методика расчёта</summary><div class="admin-method"><p><b>Активный пользователь</b> — уникальный <code>user_id</code> с любым записанным событием. Просмотры страниц без действий не учитываются.</p><p><b>Воронка</b> включает только пользователи, зарегистрировавшиеся внутри выбранного периода, и их последующие шаги внутри него же.</p><p><b>D1 / D7</b> — доля зарегистрированных пользователей с любым событием на следующий / седьмой календарный день. Незавершённые окна наблюдения исключены.</p><p>Административные аккаунты исключены. Переключатель набора данных использует флаг <code>is_test</code>. Удаление аккаунта удаляет и его события, поэтому отчёт отражает текущее состояние базы.</p></div></details>`;

  $("#trend-metric").onchange = (event) => {
    const key = event.target.value;
    const label = event.target.selectedOptions[0].textContent;
    $("#trend-chart").innerHTML = trendChart(m.daily, key, label);
  };
}

export async function analytics() {
  const query = new URLSearchParams(location.search);
  root.innerHTML = `${head("Панель метрик", "Проверяемые продуктовые показатели Nutrio для суперпользователя.", "Администрирование")}<form class="admin-filter"><div class="form-grid">${field("start", "Начало периода", query.get("start") || shift(today, -29), "date", `required max="${today}"`)}${field("end", "Конец периода", query.get("end") || today, "date", `required max="${today}"`)}${select("test", "Набор данных", [[0, "Фактические"], [1, "Учебные"]], query.get("test") === "1" ? 1 : 0)}</div><div class="admin-filter-actions"><div class="admin-periods" aria-label="Быстрый выбор периода"><button type="button" data-period="7">7 дней</button><button type="button" data-period="30" class="active">30 дней</button><button type="button" data-period="90">90 дней</button></div>${submit("Применить фильтр")}</div>${errors}</form><div id="report" class="admin-report" aria-busy="true"><div class="skeleton" role="status" aria-label="Расчёт метрик"></div></div>`;

  const form = $("form", root);
  async function load(values) {
    if (values.start > values.end) throw Error("Проверьте порядок дат.");
    $("#report").setAttribute("aria-busy", "true");
    try {
      const data = await api("/api/analytics?" + new URLSearchParams(values));
      renderReport(data);
      const url = new URL(location.href);
      url.search = new URLSearchParams(values).toString();
      history.replaceState(null, "", url);
    } finally {
      $("#report").setAttribute("aria-busy", "false");
    }
  }
  $$("[data-period]", form).forEach((button) => {
    button.onclick = () => {
      $$("[data-period]", form).forEach((item) => item.classList.toggle("active", item === button));
      form.elements.end.value = today;
      form.elements.start.value = shift(today, -(Number(button.dataset.period) - 1));
      form.requestSubmit();
    };
  });
  form.addEventListener("input", () => {
    $$("[data-period]", form).forEach((button) => button.classList.remove("active"));
  });
  formSubmit(form, load);
  await load(Object.fromEntries(new FormData(form)));
}
