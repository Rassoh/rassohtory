// The Options page: options priced wrongly by other firms, found by the player's formula and hedged with shares.

import { el, cents } from "./ui.js";
import { chartBox, panel, profitPieces, showJob } from "./job.js";
import { plot } from "./chart.js";

const NAMES = { house: "Always hedge", none: "Never hedge", mine: "Your code" };
const PIECES = [
  ["found", "Prices that were wrong", "How much cheaper you bought, or dearer you sold, than your formula says the options were worth."],
  ["costs", "Cost of hedging", "Every share you buy or sell costs a little."],
  ["chance", "Left to chance", "What the price did to you between one hedge and the next. Over many days this should come to about nothing."],
];
const waysOf = (data) => Object.keys(NAMES).filter((id) => id in data.results[data.delay]).map((id) => [id, data.results[data.delay][id]]);
const dollars = (value) => `$${value.toFixed(2)}`;

export function showOptions(page, path) {
  const offers = el("div", { class: "offers" });
  const about = el("p", { class: "quiet" });
  const price = chartBox();
  const held = chartBox();
  const equity = chartBox();
  const pieces = el("div");
  const ways = el("div");

  return showJob(page, path, {
    name: "options",
    speeds: { "2 steps a second": 2, "8 steps a second": 8, "25 steps a second": 25 },
    how: { title: "How the options desk works", steps: ({ facts }) => [
      "A call is the right to buy one share for a fixed price, the strike. These ones run out when the market closes today. If the share ends above the strike, the call pays the difference. If not, it pays nothing.",
      `In the morning, other firms show prices for eight calls. Your formula from Training says what each is really worth. If one is wrong by ${facts.margin}¢ or more, the desk buys or sells ${facts.lots} of them.`,
      "The price of the share can now ruin a good trade. So the desk hedges: it holds shares that gain when your options lose. How many it needs also comes from your formula, and changes all day.",
      `Every share you buy or sell costs ${facts.half}¢. Hedging often costs more, and hedging rarely leaves more to chance.`] },
    ways: ({ uses: [pricer], facts }) => [
      { kind: "house", name: "Always hedge", symbol: "shield", panel: el("div", { class: "tab-body" }, el("p", {}, `The desk's own rule: at each of the ${facts.steps} steps of the day, hold exactly as many shares as your formula says it needs.`),
        el("p", {}, el("a", { href: `#/unit/${pricer.unit}/${pricer.step}` }, pricer.installed ? `Your formula: ${pricer.problem}` : `Build it in Training: ${pricer.problem}`))) },
      { kind: "none", name: "Never hedge", symbol: "line", panel: el("div", { class: "tab-body" }, el("p", {}, "Trade the same options and then just wait for the close. Compare a few days with and without the hedge, or test both on other markets below."),
        el("p", { class: "quiet" }, "On some days this looks brilliant.")) }],
    mine: { name: "My hedge", entry: "hedge", part: "hedge", gets: "needed, holding, price, left", blank: "Write hedge, then run it. It's asked at every step, and gives back how many shares to hold." },
    inputs: { volatility: "how wild the share is expected to be, per year, such as 0.5", step: "which step of the day it is, from 0 to 39", news: "`\"up\"` or `\"down\"` for three steps after a headline, otherwise `None`" },
    small: "Prices and firms are made up, and one option here is for one share. Real ones are usually for 100. Results say nothing about real profits.",
    build: () => ({
      side: [panel("This morning's calls", about, offers), panel("Share price", price),
        panel(null, el("div", { class: "legend" }, el("span", {}, el("i", { class: "key held" }), "Shares you hold"), el("span", {}, el("i", { class: "key" }), "Shares needed to cancel out a small move")), held), panel("Profit so far", equity)],
      lower: [el("div", { class: "desk-lower" }, panel("Where the profit comes from", pieces), panel("The same options, hedged differently", ways))],
    }),
    draw(data, now, tick, { closed, kind }) {
      const { market } = data;
      const list = data.offers || [];
      const end = market.mids.at(-1) / 100;
      const traded = list.filter((offer) => offer.lots);
      about.textContent = `${data.product} opened at ${dollars(market.mids[0] / 100)}, with an expected volatility of ${market.volatility}. ${traded.length ? "" : "None of these is wrong enough to trade, so the desk sits this one out."}`;
      offers.replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Strike"), ["Bid", "Ask", "Your formula", "You", ...(closed ? ["Paid at the close"] : [])].map((name) => el("th", { class: "num" }, name)))),
        el("tbody", {}, list.map((offer) => el("tr", { class: offer.lots ? "live" : "" }, el("th", { scope: "row" }, dollars(offer.strike)), el("td", { class: "num" }, `${offer.bid}¢`), el("td", { class: "num" }, `${offer.ask}¢`),
          el("td", { class: "num" }, `${offer.fair.toFixed(1)}¢`), el("td", { class: "num" }, offer.lots ? `${offer.lots > 0 ? "▲ Bought" : "▼ Sold"} ${Math.abs(offer.lots)}` : "–"),
          closed && el("td", { class: "num" }, `${Math.round(100 * Math.max(0, end - offer.strike))}¢`))))));
      const marks = (market.news || []).filter(([at]) => at <= tick).map(([at, way]) => ({ at, text: way === "up" ? "News ▲" : "News ▼" }));
      const when = (at) => `Step ${at}`;
      price.replaceChildren(plot({ width: price.clientWidth, height: 180, tick, marks, when, unit: (value) => dollars(value / 100), name: "Share price and your hedging trades", lines: [["price", market.mids]], trades: now ? now.trades.filter((trade) => trade.tick <= tick).map((trade) => ({ ...trade, reason: `Now holding ${trade.position}.` })) : [] }));
      if (!now) {
        for (const box of [held, equity, pieces, ways]) box.replaceChildren(el("p", { class: "quiet" }, "Shown once your code runs."));
        return;
      }
      held.replaceChildren(plot({ width: held.clientWidth, height: 130, tick, when, zero: true, unit: String, name: "Shares held and shares needed", lines: [["price", [...data.needed, null]], ["held", now.positions]] }));
      equity.replaceChildren(plot({ width: equity.clientWidth, height: 130, tick, when, zero: true, unit: cents, name: "Profit so far", lines: [["profit", now.equity]] }));
      if (!closed) {
        for (const box of [pieces, ways]) box.replaceChildren(el("p", { class: "quiet" }, "Shown when the options run out."));
        return;
      }
      pieces.replaceChildren(profitPieces(PIECES, now.split, now.profit));
      ways.replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, ""), ["Share trades", "Cost", "Left to chance", "Profit"].map((name) => el("th", { class: "num" }, name)))),
        el("tbody", {}, waysOf(data).map(([id, there]) => el("tr", { class: id === kind ? "live" : "" }, el("th", { scope: "row" }, NAMES[id]), el("td", { class: "num" }, there.trade_count),
          el("td", { class: "num" }, cents(there.split.costs)), el("td", { class: "num" }, cents(there.split.chance)), el("td", { class: "num" }, cents(there.profit)))))));
    },
  });
}
