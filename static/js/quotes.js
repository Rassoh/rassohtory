// The Quotes page: the desk as a market maker, with customers coming to its two prices.

import { el, cents, plural } from "./ui.js";
import { chartBox, panel, profitPieces, showJob } from "./job.js";
import { plot } from "./chart.js";

const WHO = { customers: "A customer", faster: "A faster firm", crossed: "Another firm, at its price", close: "Closing out" };
const PIECES = [
  ["customers", "Earned from customers", "How far your prices were from the middle, on every trade with a customer."],
  ["faster", "Lost to faster firms", "The price jumped and somebody traded with your old price before your new one arrived."],
  ["moves", "Price moves on shares you held", "What the shares you were holding, or owed, gained or lost while the price moved."],
  ["crossed", "Paid to trade at once", "Your bid reached their ask, or your ask their bid, so you traded straight away at the other firms' price."],
  ["close", "Closing out", "At the end of the day you trade whatever you still hold at the other firms' prices, which are worse."],
];

export function showQuotes(page, path) {
  const chart = chartBox();
  const held = chartBox();
  const pieces = el("div");
  const tape = el("div", { class: "tape" });
  const summary = el("div");
  let firms = {};       // names of the ones that can stand in the street

  return showJob(page, path, {
    name: "quotes",
    speeds: { "20 ms a second": 20, "60 ms a second": 60, "200 ms a second": 200 },
    how: { title: "How making a market works", steps: ({ facts }) => [
      "On the Trade page, you pay the gap between bid and ask every time. Here you earn it. The grey lines are the other firms' prices, and the gap between them is wide.",
      "You put your own two prices inside that gap. A customer who wants to sell takes your bid, and one who wants to buy pays your ask. Buy from one, sell to the next, and the difference is yours.",
      `Customers go to the best price, but each has a limit. If every price is too far from the middle for them, they leave. You show ${facts.shown} shares at a time, and may hold up to ${facts.hold} either way.`,
      "Two things cost you money. The price can move while you're holding shares. And when it jumps, faster firms trade with your old price before your new one gets there."] },
    ways: ({ facts }) => [{ kind: "house", name: "House quotes", symbol: "bank", panel: el("div", { class: "tab-body" },
      el("p", {}, "The desk's own simple prices, so you can see customers arrive straight away:"),
      el("ul", {}, Object.entries(facts.away).map(([stock, away]) => el("li", {}, `${stock}: buy ${away}¢ below the middle, sell ${away}¢ above it.`))),
      el("p", { class: "quiet" }, "They follow the middle price and nothing else. They don't care what the desk is holding, or what kind of day it is.")) }],
    mine: { name: "My quotes", entry: "quote", part: "quotes", gets: "bid, ask, line, position", blank: "Write quote, then run it. It gives back two prices, the bid and the ask you'd like to show." },
    inputs: { time: "how many ms the market has been open, from 0 to 399", limit: "the most shares you may hold, either way", news: "`\"up\"` or `\"down\"` for 30 ms after a headline, otherwise `None`" },
    small: "Customers, prices and other firms are all made up, and the exchange charges market makers nothing here. Results say nothing about real profits.",
    build(info, again) {
      firms = Object.assign({}, ...info.streets.map((street) => street.firms));
      const tools = info.game.tools.filter((tool) => tool.installed);
      const line = el("select", { disabled: !tools.length }, tools.length ? tools.map((item) => el("option", { value: item.id, selected: item.id === again?.tool }, item.title)) : el("option", {}, "None built yet"));
      const size = el("input", { type: "number", min: 2, max: 100, value: again?.size ?? 20 });
      // Once a round for quotes is open, its firms can stand in the street for practice too.
      const street = el("select", {}, el("option", { value: "" }, "Nobody"), info.streets.map((item) => el("option", { value: item.id, selected: item.id === again?.street }, `Firms from “${item.title}”`)));
      return {
        controls: { ...(info.streets.length ? { street: { name: "Beside you", box: street, read: () => street.value || null } } : {}), tool: { name: "Line", box: line, read: () => (tools.length ? line.value : null) }, size: { name: "Window", box: size, read: () => Number(size.value) } },
        side: [
          panel(null, el("div", { class: "legend" }, el("span", {}, el("i", { class: "key" }), "Best of the other firms"), el("span", {}, el("i", { class: "key average" }), "Your prices"),
            el("span", {}, "▲ you bought"), el("span", {}, "▼ you sold"), el("span", { class: "caught" }, "▲▼ to a faster firm")), chart),
          panel("Shares you hold", held)],
        lower: [el("div", { class: "desk-lower" }, panel("Where the profit comes from", pieces), panel("Trades", tape)), panel("What a faster desk would be worth", summary)],
      };
    },
    draw(data, now, tick, { closed, kind }) {
      const { market } = data;
      const trades = now ? now.trades.filter((trade) => trade.tick <= tick) : [];
      const sides = (at) => now.quotes.map((pair) => pair[at]);
      const marks = (market.news || []).filter(([at]) => at <= tick).map(([at, way]) => ({ at, text: way === "up" ? "News ▲" : "News ▼" }));
      chart.replaceChildren(plot({ width: chart.clientWidth, height: 320, tick, marks, unit: (value) => `${value}¢`, name: "The other firms' prices, your prices and your trades",
        lines: [["price", now?.others?.[0] || market.bids], ["price", now?.others?.[1] || market.asks], ...(now ? [["average", sides(0)], ["average", sides(1)]] : [])],
        trades: trades.map((trade) => ({ ...trade, tone: trade.who === "faster" ? "caught" : "", reason: `${WHO[trade.who]}, with the middle at ${trade.middle}¢.` })) }));
      held.replaceChildren(now ? plot({ width: held.clientWidth, height: 120, tick, lines: [["held", now.positions]], zero: true, unit: String, name: "Shares held at each moment" }) : el("p", { class: "quiet" }, "Shown once your code runs."));
      tape.replaceChildren(trades.length ? el("table", {},
        el("thead", {}, el("tr", {}, ["Time", "You", "Price", "Middle", "With"].map((name) => el("th", {}, name)))),
        el("tbody", {}, [...trades].reverse().map((trade) => el("tr", { class: trade.who === "faster" ? "caught" : "" }, el("td", {}, `${trade.tick} ms`),
          el("td", {}, `${trade.side === "buy" ? "▲ Bought" : "▼ Sold"} ${trade.shares}`), el("td", {}, `${trade.price}¢`), el("td", {}, `${trade.middle}¢`), el("td", {}, WHO[trade.who])))))
        : el("p", { class: "quiet" }, now ? "Nobody has traded with you yet." : "Every trade is listed here."));
      if (!now || !closed) {
        pieces.replaceChildren(el("p", { class: "quiet" }, now ? `${cents(now.equity[tick])} so far. Split up when the market closes.` : "Shown once your code runs."));
        summary.replaceChildren(el("p", { class: "quiet" }, "Shown when the market closes."));
        return;
      }
      const { you, others, left } = now.count;
      pieces.replaceChildren(profitPieces(PIECES.filter(([id]) => id !== "crossed" || now.trades.some((trade) => trade.who === "crossed")), now.split, now.profit),
        now.rivals ? el("p", { style: "margin-top:10px" }, "The firms beside you: ", Object.entries(now.rivals).sort((a, b) => b[1] - a[1]).map(([firm, made]) => `${firms[firm]} ${cents(made)}`).join(", "), ".") : "",
        el("p", { class: "quiet", style: "margin-top:10px" }, `Of ${plural(you + others + left, "customer")}, ${you} traded with you, ${others} with another firm, and ${left} left because every price was too far away for them.`));
      drawSetups(summary, data, kind);
    },
  });
}

function drawSetups(box, data, kind) {
  const named = ({ fast_code: fast, rack, link }) => {
    const text = [fast && "fast code", link ? "microwave link" : rack && "server rack"].filter(Boolean).join(" and ") || "neither";
    return text[0].toUpperCase() + text.slice(1);
  };
  box.replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Same code, with"), ["Delay", "Lost to faster firms", "Profit"].map((name) => el("th", { class: "num" }, name)))),
    el("tbody", {}, data.setups.map((option) => {
      const there = data.results[option.delay][kind];
      const live = option.delay === data.delay;
      return el("tr", { class: live ? "live" : "" }, el("th", { scope: "row" }, named(option), live && " (you)"), el("td", { class: "num" }, `${option.delay} ms`),
        el("td", { class: "num" }, cents(there.split.faster)), el("td", { class: "num" }, cents(there.profit)));
    }))),
  el("p", { class: "quiet", style: "margin-top:10px" }, "The delay is how long a new price of yours takes to reach the exchange. Until then, everyone can still trade with the old one. Fast code means a line that passed its speed trial."));
}
