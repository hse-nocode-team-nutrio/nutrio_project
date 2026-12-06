import { $, $$, api, e, icon, toast } from "./ui.js";

export function favoriteButton(id, name, pressed = false) {
  return `<button type="button" class="iconbtn favorite-toggle" data-favorite-id="${e(id)}" aria-label="Избранное: ${e(name)}" aria-pressed="${pressed}">${icon("heart")}</button>`;
}

export async function favoritesPicker(container, pick, changed) {
  let foods = [];
  let revision = 0;
  function sync() {
    const ids = new Set(foods.map(f => String(f.id)));
    $$("[data-favorite-id]").forEach(b => b.setAttribute("aria-pressed", String(ids.has(b.dataset.favoriteId))));
  }
  async function refresh() {
    const token = ++revision;
    const result = await api("/api/foods?filter=pinned");
    if (token !== revision || !container.isConnected) return;
    foods = result.foods;
    container.hidden = !foods.length;
    container.innerHTML = `<h3>Избранные ингредиенты</h3><div class="chips">${foods.map((f,i) =>
      `<button type="button" class="chip" data-pin="${i}">${e(f.name)} ${icon("plus")}</button>`).join("")}</div>`;
    $$("[data-pin]", container).forEach(b => b.onclick = () => pick(foods[Number(b.dataset.pin)]));
    sync();
  }
  const screen = $("#content");
  // The screen can be redrawn in place when the onboarding step changes.
  screen.onclick = async ev => {
    const button = ev.target.closest("[data-favorite-id]");
    if (!button || !container.isConnected || button.disabled) return;
    button.disabled = true;
    try {
      await api("/api/foods", { action: "favorite", id: Number(button.dataset.favoriteId),
        value: button.getAttribute("aria-pressed") !== "true" });
      await refresh();
      if (changed) await changed();
    } catch (ex) { toast(ex.message); }
    finally { button.disabled = false; }
  };
  await refresh();
  return {sync, refresh};
}
