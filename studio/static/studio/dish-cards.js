import { $, api, btn, e, icon, toast } from "./ui.js";
import { norm } from "./tastes.js";

// Index matches the photo position in the two 4 × 3 sheets.
const photos = [
  ["Сырники с йогуртом и ягодами", "молоко яйца пшеница творог малина голубика"],
  ["Овсянка с бананом и ягодами", "овёс орехи банан голубика"],
  ["Омлет со шпинатом", "яйца молоко томаты шпинат"],
  ["Тост с авокадо", "пшеница авокадо редис"],
  ["Творожная запеканка с ягодами", "молоко яйца творог голубика"],
  ["Блинчики с яблоком", "яйца молоко пшеница яблоко корица"],
  ["Вафли с клубникой", "пшеница молоко яйца клубника"],
  ["Пшённая каша с тыквой", "пшено тыква"],
  ["Йогурт с гранолой", "молоко орехи овёс голубика"],
  ["Хумус с овощами", "нут кунжут морковь огурец"],
  ["Фруктовый салат", "киви банан манго клубника"],
  ["Чиа-пудинг с манго", "чиа кокос манго"],
  ["Лосось с брокколи", "рыба лосось брокколи лимон"],
  ["Курица с рисом и овощами", "мясо курица рис морковь"],
  ["Паста с томатами", "пшеница томаты базилик"],
  ["Тыквенный суп", "тыква семечки"],
  ["Борщ с говядиной", "мясо говядина свёкла"],
  ["Гречка с грибами", "гречка грибы"],
  ["Тефтели с пюре", "мясо говядина молоко картофель"],
  ["Боул с тофу и рисом", "соя тофу рис авокадо огурец"],
  ["Салат с креветками", "ракообразные креветки авокадо"],
  ["Греческий салат", "молоко сыр томаты огурец оливки"],
  ["Карри из нута", "нут овощи"],
  ["Запечённые баклажаны", "баклажаны перец кабачки"],
];
export function dishPhoto(i, caption="") {
  const pos = i % 12;
  return `<div class="dish-photo ${i < 12 ? "brunch" : i < 24 ? "dinner" : "everyday"}" style="background-position:${pos % 4 * 100/3}% ${Math.floor(pos/4)*50}%">
    ${caption ? `<strong>${e(caption)}</strong>` : ""}</div>`;
}
function deck(a) {
  const blocked = new Set((a.allergens || []).map(norm));
  if (a.diet === "Веганское") ["молоко","яйца"].forEach(x => blocked.add(x));
  if (["Веганское","Вегетарианское"].includes(a.diet)) ["рыба","морепродукты"].forEach(x => blocked.add(x));
  if (["Веганское","Вегетарианское","Пескетарианское"].includes(a.diet)) blocked.add("мясо");
  if (blocked.has("лактоза")) blocked.add("молоко");
  if (blocked.has("глютен")) ["пшеница","овес"].forEach(x => blocked.add(x));
  if (blocked.has("морепродукты")) blocked.add("ракообразные");
  return Array.from({length:12}, (_,i) => [i,i+12]).flat()
    .filter(i => !norm(photos[i].join(" ")).split(" ").some(t => blocked.has(t)));
}

export function swipe(a, finish) {
  const host = $("#swipe"), cards = deck(a);
  if (!cards.length) return finish(true);
  const own = (key, name) => a[key].some(v => norm(v) === norm(name));
  const rated = i => own("likes", photos[i][0]) || own("dislikes", photos[i][0]);
  cards.sort((x,y) => Number(rated(x))-Number(rated(y)));
  let index = 0, busy = false;
  const history = [];
  const abort = new AbortController();
  async function save(change) {
    if (busy) return false;
    busy = true;
    host.closest("form").setAttribute("aria-busy","true");
    const buttons = [...host.closest("form").querySelectorAll("button")];
    buttons.forEach(b => b.disabled = true);
    try {
      if (change) {
        const result = await api("/api/profile", {action:"tastes", ...change});
        Object.assign(a, result.answers);
      }
      return true;
    } catch (err) {
      toast(err.message);
      return false;
    } finally {
      busy = false;
      buttons.forEach(b => b.disabled = false);
      host.closest("form")?.removeAttribute("aria-busy");
    }
  }
  async function vote(key) {
    if (busy || index >= cards.length) return;
    const name = photos[cards[index]][0];
    const previous = {likes:a.likes, dislikes:a.dislikes};
    const updated = {};
    for (const k of ["likes","dislikes"])
      updated[k] = a[k].filter(v => norm(v) !== norm(name));
    if (key) updated[key].push(name);
    if (!await save(key ? updated : null)) return;
    history.push(key ? previous : null);
    index++;
    if (index === cards.length) return finish(false);
    draw();
  }
  function draw() {
    const i = cards[index];
    const name = photos[i][0];
    host.innerHTML = `<div class="between"><span>${index+1} из ${cards.length}</span>
      ${btn("undo", "Отменить", "ghost small")}</div>
      <div class="swipe-face">${dishPhoto(i,name)}${rated(i) ? `<span class="tag">${own("likes",name)?"Люблю":"Не люблю"}</span>` : ""}</div>
      <div class="votes">
        <button type="button" id="dislike">${icon("close")}Не люблю</button>
        ${btn("skip-dish","Пропустить","ghost small")}
        <button type="button" id="like">${icon("heart")}Люблю</button>
      </div>`;
    $("#like").onclick = () => vote("likes");
    $("#dislike").onclick = () => vote("dislikes");
    $("#skip-dish").onclick = () => vote(null);
    const face = $(".swipe-face", host);
    let start;
    face.onpointerdown = ev => {
      if (busy || !ev.isPrimary) return;
      start = ev.clientX;
      face.setPointerCapture(ev.pointerId);
    };
    face.onpointermove = ev => {
      if (start == null) return;
      const x = Math.max(-100, Math.min(100, ev.clientX - start));
      face.style.transform = `translateX(${x}px) rotate(${x/10}deg)`;
    };
    face.onpointerup = ev => {
      if (start == null) return;
      const x = ev.clientX - start;
      face.onpointercancel();
      if (Math.abs(x)>55) vote(x>0 ? "likes" : "dislikes");
    };
    face.onpointercancel = () => { start = null; face.style.transform = ""; };
    $("#undo").disabled = !index;
    $("#undo").onclick = async () => {
      if (index && !busy && await save(history.at(-1))) {
        history.pop();
        index--;
        draw();
      }
    };
  }
  document.addEventListener("keydown", ev => {
    if (!host.isConnected || ev.altKey || ev.metaKey || ev.ctrlKey || ev.repeat) return;
    if (ev.key === "ArrowRight") vote("likes");
    if (ev.key === "ArrowLeft") vote("dislikes");
  }, {signal:abort.signal});
  draw();
  return () => abort.abort();
}
