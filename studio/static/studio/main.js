import { $, page, fmt, failure, toast, navigation } from "./ui.js";

async function start() {
  if (page === "home") {
    $("#demo-grams").oninput = (ev) => {
      const g = Number(ev.target.value);
      $("#demo-value").textContent =
        g > 0 && g <= 10000
          ? `${fmt(0.92 * g)} ккал · Б ${fmt(0.0338 * g)} · Ж ${fmt(0.0062 * g)} · У ${fmt(0.1994 * g)} г`
          : "Введите вес от 1 до 10 000 г.";
    };
    return;
  }
  navigation();
  const screens = {
    login: ["personal", "auth"],
    register: ["personal", "auth"],
    forgot: ["personal", "auth"],
    reset: ["personal", "auth"],
    onboarding: ["personal", "onboarding"],
    profile: ["personal", "personal"],
    settings: ["personal", "personal"],
    dashboard: ["journal", "journal"],
    diary: ["journal", "journal"],
    calculator: ["kitchen", "calculator"],
    foods: ["kitchen", "foods"],
    "photo-analysis": ["intelligence", "photo"],
    menu: ["menu", "planner"],
    assistant: ["intelligence", "chat"],
    analytics: ["analytics", "analytics"],
  };
  const [module, render] = screens[page];
  const handlers = await import("./" + module + ".js");
  await handlers[render]();
  if (["dashboard", "diary", "foods"].includes(page)) {
    setTimeout(async () => {
      try {
        const { notice } = await import("./intelligence.js");
        await notice();
      } catch (err) {
        toast(err.message);
      }
    }, 1200);
  }
}
window.addEventListener("unhandledrejection", (event) => {
  toast(event.reason?.message || "Повторите действие");
  event.preventDefault();
});
start().catch(failure);
