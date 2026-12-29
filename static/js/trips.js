// "Your best and worst trips": what each one made, from holding nothing to holding nothing again.

import { cents, el, plural } from "./ui.js";

// Splits one day's trades into trips. A trade that goes from owning shares to being short
// ends one trip and starts the next.
export function tripsOf(trades) {
  const trips = [];
  let open = null;
  let held = 0;
  for (const { tick, side, shares, price, fee, reason } of trades) {
    const way = side === "buy" ? 1 : -1;
    const closing = held * way < 0 ? Math.min(shares, Math.abs(held)) : 0;
    for (const count of [closing, shares - closing]) {
      if (!count) continue;
      open ||= { from: tick, way, most: 0, made: 0, reason };
      held += way * count;
      open.made -= way * count * price + (fee * count) / shares;
      open.most = Math.max(open.most, Math.abs(held));
      if (held === 0) {
        trips.push({ ...open, to: tick, made: Math.round(open.made) });
        open = null;
      }
    }
  }
  return trips;
}

const average = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;

// `show(trip)` puts one of them on the chart.
export function tripsPanel(show) {
  const body = el("div", { class: "trips" });
  const panel = el("section", { class: "panel" }, el("h2", {}, "Your best and worst trips"), body);

  function draw(now, closed) {
    if (!now || !closed) {
      body.replaceChildren(el("p", { class: "quiet" }, "A trip starts when you buy or sell, and ends when you hold nothing again. They're listed here when the market closes."));
      return;
    }
    const trips = tripsOf(now.trades);
    if (!trips.length) { body.replaceChildren(el("p", { class: "quiet" }, "Nothing was traded today.")); return; }
    const won = trips.filter((trip) => trip.made > 0).map((trip) => trip.made);
    const lost = trips.filter((trip) => trip.made <= 0).map((trip) => trip.made);
    const lengths = trips.map((trip) => trip.to - trip.from).sort((a, b) => a - b);
    const sorted = [...trips].sort((a, b) => a.made - b.made);
    const few = Math.min(3, Math.floor(trips.length / 2));
    const row = (trip) => el("tr", {}, el("td", {}, `${trip.from} to ${trip.to} ms`), el("td", {}, `${trip.way > 0 ? "Owned" : "Short"} ${trip.most}`), el("td", { class: `num ${trip.made > 0 ? "good" : "warn"}` }, cents(trip.made)),
      el("td", { class: "why" }, trip.reason), el("td", { class: "num" }, el("button", { class: "quiet-button", onclick: () => show(trip) }, "Show me")));
    const list = (title, some) => el("div", {}, el("h3", {}, title), el("div", { class: "scroll" }, el("table", {}, el("tbody", {}, some.map(row)))));
    body.replaceChildren(
      el("p", {}, `${plural(trips.length, "trip")} today, and ${won.length} of them made money.`, won.length ? ` A good one made ${cents(Math.round(average(won)))} on average.` : "", lost.length ? ` The others came to ${cents(Math.round(average(lost)))} each.` : "",
        ` Half of them were over within ${lengths[Math.floor(lengths.length / 2)]} ms.`),
      trips.length < 2 ? list("The only one", trips) : el("div", { class: "both" }, list("Worst", sorted.slice(0, few)), list("Best", sorted.slice(-few).reverse())));
  }
  return { panel, draw };
}
