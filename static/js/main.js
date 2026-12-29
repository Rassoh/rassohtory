import { $, api, banner, el, plural, REOPEN } from "./ui.js";
import { showMap } from "./map.js";
import { showUnit } from "./unit.js";
import { showDesk } from "./desk.js";
import { startWindow } from "./window.js";

let leave = null;    // tidies up the page being left, for example saving the editor
let visit = 0;

export async function refreshStanding(game) {
  const found = game || await api("/api/game");
  const { rank, xp, streak, credits, spent, reviews, parts } = found;
  if (!reviews || !parts) throw new Error(REOPEN);
  const span = rank.next_at ? (xp - rank.floor) / (rank.next_at - rank.floor) : 1;
  $("#standing").replaceChildren(
    el("span", { title: "Days in a row you've played" }, streak ? `${streak} day streak` : "No streak yet"),
    reviews.due.length ? el("a", { class: "tag blue", href: "#/", style: "text-decoration:none", title: "Problems to solve again today" }, `${reviews.due.length} due`) : "",
    el("a", { class: "tag yellow", href: "#/desk/upgrades", style: "text-decoration:none", title: "Spend these on desk upgrades" }, plural(credits, "credit")),
    el("div", { class: "rank", title: `${rank.next_at ? `${rank.next_at - xp} XP to ${rank.next_title}` : "Top rank"}${spent ? `. ${spent} XP spent on hints and answers` : ""}` },
      el("span", {}, el("b", {}, rank.title), `${xp} XP`),
      el("div", { class: "bar" }, el("i", { style: `width:${Math.round(span * 100)}%` }))),
  );
  return found;
}

async function route() {
  const current = ++visit;
  if (leave) { await leave(); leave = null; }
  const [, section, ...rest] = location.hash.slice(1).split("/");
  document.querySelectorAll("[data-nav]").forEach((link) => {
    const active = section === "desk" ? "desk" : "map";
    if (link.dataset.nav === active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  const page = $("#page");
  try {
    let done;
    if (section === "unit") done = await showUnit(page, rest[0], rest[1]);
    else if (section === "desk") done = await showDesk(page, rest);
    else done = await showMap(page, rest[0]);
    if (current !== visit) { done?.(); return; }
    leave = done || null;
    banner("");
  } catch (error) {
    if (current === visit) banner(error.message);
  }
  window.scrollTo(0, 0);
}

window.addEventListener("hashchange", route);
startWindow();
// Lets the app's server know a window is open, so it can stop itself later.
setInterval(() => api("/api/ping", {}).then(() => {}, () => {}), 30_000);
route();
refreshStanding().catch(() => {});
