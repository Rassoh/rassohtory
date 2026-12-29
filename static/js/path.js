// The player's path: topics from any tree in a recommended order, and which one comes next.

import { api, el, ring, toast } from "./ui.js";

const startOf = (unit) => `#/unit/${unit.id}${unit.next ? `/${unit.next}` : ""}`;
const wordFor = (unit) => (unit.finished ? "Continue" : "Start");

// For the Training page. `choose` shows a topic on the map, `redraw` starts the page afresh.
export function pathCard({ path, units }, choose, redraw) {
  if (!path) return "";
  const byId = new Map(units.map((unit) => [unit.id, unit]));
  const next = byId.get(path.next);
  const topic = (unit, note) => el("li", {},
    el("button", { class: "link", onclick: () => choose(unit.id) }, unit.title), note && el("small", {}, note));
  const others = path.all.filter((item) => item.id !== path.id);
  return el("section", { class: "card path" },
    el("div", { class: "row" }, el("div", {}, el("p", { class: "quiet" }, "Your path"), el("h2", {}, path.title)),
      el("span", { class: "row share" }, ring(path.done / Math.max(1, path.total), "blue"), `${path.done} of ${path.total}`)),
    next ? el("ol", {}, topic(next, path.opens ? `Next. It opens “${path.opens}”` : "Next"), path.after.map((id) => topic(byId.get(id))))
      : el("p", { class: "quiet" }, "You've finished every topic on this path."),
    next && el("a", { class: "button primary", href: startOf(next) }, wordFor(next)),
    others.length > 0 && el("details", {}, el("summary", {}, "Change path"), others.map((item) => el("button", { class: "other", onclick: async () => {
      await api("/api/path", { path: item.id });
      toast(`Your path is now ${item.title}. Everything you've done still counts.`);
      redraw();
    } }, el("b", {}, item.title), el("small", {}, item.about)))));
}

// For a finished topic: where to go from here.
export function onwardCard({ path, units }, unitId) {
  const next = path && path.next !== unitId && units.find((unit) => unit.id === path.next);
  if (!next) return "";
  return el("section", { class: "card onward" }, el("p", { class: "quiet" }, `Topic finished. Next on your path to ${path.title}:`),
    el("b", {}, next.title), el("a", { class: "button primary", href: startOf(next) }, wordFor(next)));
}
