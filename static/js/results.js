// The Results page: every real day the desk has traded, and what they add up to.

import { api, el, cents, money, plural, tag } from "./ui.js";
import { refreshStanding } from "./main.js";
import { deskHead } from "./desk.js";
import { plot } from "./chart.js";

const SHOWN = 20;
const whole = (value) => money(Math.round(value));

export async function showResults(page) {
  const { game, days, summary, kinds, milestones, own, rounds_open, deals_open } = await api("/api/desk/results");
  refreshStanding(game);
  const head = deskHead({ days_traded: days.length, rounds_open, deals_open, game }, "results");
  if (!summary) {
    page.replaceChildren(head, el("section", { class: "card" }, el("h2", {}, "No real days yet"),
      el("p", { class: "quiet" }, "Your first one goes on the record here."), el("div", { class: "row", style: "margin-top:12px" }, el("a", { class: "button primary", href: "#/desk" }, "To the desk"))));
    return null;
  }

  const figure = (name, value, about) => el("section", { class: "card figure" }, el("span", { class: "quiet" }, name), el("strong", {}, value), about && el("small", { class: "quiet" }, about));
  const figures = el("div", { class: "figures" },
    figure("Your account", money(summary.total), `after ${plural(summary.days, "real day")}`),
    figure("An average day", whole(summary.average), `best ${money(summary.best)}, worst ${money(summary.worst)}`),
    figure("Days that made money", `${summary.won} of ${summary.days}`, summary.run > 1 ? `${summary.run} in a row at best${summary.running === summary.run ? ", and that's now" : ""}` : null),
    ownFigure(own.fall, "Worst fall", "How much of the account's value was lost from a high point to a later low one, starting with $100. Your code works this out.",
      (value) => `${(100 * value).toFixed(1)}%`),
    ownFigure(own.scorecard, "Sharpe ratio", summary.days < 2 ? "Needs at least two days." : "Average day divided by how much the days differ. Higher means steadier. Your code works this out.", (value) => value.toFixed(2)));

  const chart = el("div", { class: "desk-chart" });
  const bars = el("div", { class: "bars tall" });
  const top = Math.max(1, ...days.map((day) => Math.abs(day.profit)));
  const recent = days.slice(-100);
  bars.replaceChildren(...recent.map((day) => el("i", { class: day.profit < 0 ? "loss" : "", title: `Day ${day.day}, ${kinds[day.kind].toLowerCase()}: ${cents(day.profit)}` },
    el("b", { style: `--h:${(100 * Math.abs(day.profit)) / top}%` }))));
  const draw = () => chart.replaceChildren(plot({ width: chart.clientWidth, height: 220, tick: summary.days, lines: [["profit", [0, ...summary.account]]], zero: true, unit: money,
    dots: summary.days <= 40, when: (at) => (at ? `Day ${at}` : "Start"), name: "Your account after each real day" }));

  const table = (title, about, rows, name) => el("section", { class: "panel" }, el("h2", {}, title), el("p", { class: "quiet" }, about),
    el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, ""), el("th", { class: "num" }, "Days"), el("th", { class: "num" }, "Made money"), el("th", { class: "num" }, "Average day"))),
      el("tbody", {}, rows.map((row) => el("tr", {}, el("th", { scope: "row" }, name(row)), el("td", { class: "num" }, row.days), el("td", { class: "num" }, row.won), el("td", { class: "num" }, whole(row.average)))))));
  const splits = [
    summary.kinds.length > 1 && table("By kind of day", "Where your setup earns its money, and where it gives it back.", summary.kinds, (row) => kinds[row.name]),
    summary.stocks.length > 1 && table("By stock", "The same, for each stock you've traded.", summary.stocks, (row) => row.name),
    summary.versions.length > 1 && table("By version of your code", "Two versions rarely met the same days, so wait for a good number of days before you believe a difference.",
      summary.versions.slice(-8).reverse(), (row) => setupName(row.name)),
  ].filter(Boolean);

  const list = el("tbody");
  const more = el("button", { onclick: () => { fill(days.length); more.remove(); } }, `Show all ${days.length} days`);
  const fill = (count) => list.replaceChildren(...days.slice(-count).reverse().map((day) => el("tr", {},
    el("td", {}, `Day ${day.day}`), el("td", {}, kinds[day.kind]), el("td", {}, day.product), el("td", {}, setupName(setupOf(day))),
    el("td", { class: "num" }, day.delay === null ? "–" : `${day.delay} ms`), el("td", { class: "num" }, day.trade_count), el("td", { class: `num ${day.profit > 0 ? "good" : ""}` }, money(day.profit)),
    el("td", { class: "num" }, el("a", { href: `#/desk/${day.job && day.job !== "trade" ? `${day.job}/` : ""}day/${day.day}` }, "Look again")))));
  fill(SHOWN);

  page.replaceChildren(head, figures,
    el("section", { class: "panel" }, el("h2", {}, "Your account"), chart, el("h2", { style: "margin-top:14px" }, recent.length < days.length ? "Your last 100 days" : "Each day"), bars),
    ...(splits.length ? [el("div", { class: "splits" }, splits)] : []),
    el("section", { class: "panel" }, el("h2", {}, "Goals"), el("p", { class: "quiet" }, "Each pays once, the first time your account gets there."),
      el("div", { class: "row", style: "margin-top:10px" }, milestones.map((item) => tag(`${item.reached ? "✓ " : ""}$${item.goal / 100} pays ${item.credits} credits`, item.reached ? "green" : "")))),
    el("section", { class: "panel" }, el("h2", {}, "Every day"),
      el("table", {}, el("thead", {}, el("tr", {}, ["", "Kind", "Stock", "Traded by"].map((name) => el("th", {}, name)), ["Delay", "Trades", "Profit", ""].map((name) => el("th", { class: "num" }, name)))), list),
      days.length > SHOWN ? el("div", { class: "row", style: "margin-top:12px" }, more) : ""));
  draw();
  window.addEventListener("resize", draw);
  return () => window.removeEventListener("resize", draw);
}

// Whose code traded, from what the server calls it: "house", "7" for a version of the
// player's code, or one of the other jobs first, as in "quotes 7".
const JOBS = { quotes: "Quotes", clients: "Clients", options: "Options", crosses: "Two exchanges" };
const WAYS = { house: "the desk's way", plan: "order plan", none: "never hedged" };
function setupName(name) {
  const [who, job] = name.split(" ").reverse();
  if (!job) return who === "house" ? "House rule" : `Version ${who}`;
  return `${JOBS[job]}, ${WAYS[who] || `version ${who}`}`;
}
const setupOf = (day) => `${day.job && day.job !== "trade" ? `${day.job} ` : ""}${day.version || day.strategy}`;

// A number the player's own code works out, or where to go and write it.
function ownFigure(part, name, about, show) {
  const value = part.values?.[0];
  return el("section", { class: `card figure${part.installed ? "" : " empty"}` }, el("span", { class: "quiet" }, name),
    part.installed ? el("strong", {}, typeof value === "number" ? show(value) : "No answer") : el("strong", {}, "Not built yet"),
    el("small", { class: "quiet" }, part.problem_with ? `Your code stopped: ${part.problem_with}` : about, " ",
      part.unit ? el("a", { href: `#/unit/${part.unit}/${part.step}` }, part.installed ? "Your code" : `Build it: ${part.problem}`) : ""));
}
