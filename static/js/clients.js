// The Clients page: a large order from a client, spread over the day.

import { el, cents, svg } from "./ui.js";
import { chartBox, panel, profitPieces, showJob } from "./job.js";
import { plot } from "./chart.js";

const NAMES = { house: "Even split", plan: "Your order plan", mine: "Your code" };
const PIECES = [
  ["fee", "The client's fee", "A fixed amount for every share of the order."],
  ["push", "Pushing the price", "What it cost that your own trades moved the price while you were trading."],
  ["gap", "The gap", "You buy at the ask and sell at the bid, while the day's average is taken from the middle."],
  ["timing", "Timing", "Whether you traded at better or worse moments than everybody else."],
];
const waysOf = (data) => Object.keys(NAMES).filter((id) => id in data.results[data.delay]).map((id) => [id, data.results[data.delay][id]]);

export function showClients(page, path) {
  const order = el("p", { class: "order" });
  const shares = chartBox();
  const price = chartBox();
  const pieces = el("div");
  const ways = el("div");

  return showJob(page, path, {
    name: "clients",
    speeds: { "1 minute a second": 1, "4 minutes a second": 4, "12 minutes a second": 12 },
    how: { title: "How client orders work", steps: ({ facts }) => [
      "A client wants to buy or sell far more shares than the market can take at once, so they give the order to you.",
      "You promise them the day's average price, whatever happens. If you buy for less than that, the difference is yours. If you pay more, you pay it.",
      `The day has ${facts.minutes} minutes, and you decide how many shares to trade in each one. If you trade a lot while hardly anybody else does, you push the price away from you. It's back to normal a minute later.`,
      `The client also pays a fee of ${facts.fee.AXQ}¢ for every share of AXQ, or ${facts.fee.BRZ}¢ for BRZ. Stormy days pay 2¢ more.`] },
    ways: ({ uses: [plan] }) => [
      { kind: "house", name: "Even split", symbol: "bank", panel: el("div", { class: "tab-body" }, el("p", {}, "The desk's own simple way: the same number of shares every minute, from the first to the last."),
        el("p", { class: "quiet" }, "It doesn't care when the market is busy, or what the price is doing.")) },
      { kind: plan.installed ? "plan" : "house", name: "Order plan", symbol: "clock", panel: el("div", { class: "tab-body" },
        el("p", {}, "Your plan from Training. It gets the size of the order and the usual volume of each minute, and splits the order before the day starts."),
        el("p", {}, el("a", { href: `#/unit/${plan.unit}/${plan.step}` }, plan.installed ? `Your code: ${plan.problem}` : `Build it in Training: ${plan.problem}`))) }],
    mine: { name: "My code", entry: "work", part: "work", gets: "left, minute, price, volumes", blank: "Write work, then run it. It's asked once a minute, and gives back how many shares to trade now." },
    inputs: { side: "`\"buy\"` or `\"sell\"`, what the client wants", shares: "the size of the whole order", average: "the average price that everybody has paid so far today",
      news: "`\"up\"` or `\"down\"` for two minutes after a headline, otherwise `None`" },
    small: "Clients, prices and volumes are made up, so results say nothing about real profits.",
    build: () => ({
      side: [panel(null, order), panel(null, el("div", { class: "legend" }, el("span", {}, el("i", { class: "key box" }), "Everybody else's shares"), el("span", {}, el("i", { class: "key box yours" }), "Yours"),
        el("span", {}, el("i", { class: "key usual" }), "Usual for this minute")), shares), panel("Price", price)],
      lower: [el("div", { class: "desk-lower" }, panel("Where the profit comes from", pieces), panel("The same order, done differently", ways))],
    }),
    draw(data, now, tick, { closed, kind }) {
      const { market } = data;
      const buying = market.side === "buy";
      const done = now ? now.trades.filter((trade) => trade.tick <= tick) : [];
      const traded = done.reduce((sum, trade) => sum + trade.shares, 0);
      order.replaceChildren(el("b", {}, `“${buying ? "Buy" : "Sell"} ${market.shares} shares of ${data.product} for us today.”`), " ",
        el("span", { class: "quiet" }, closed && now ? `Done. Your average price was ${now.paid.toFixed(1)}¢, and the day's was ${market.average.toFixed(1)}¢.` : `${traded} done, ${market.shares - traded} to go.`));
      shares.replaceChildren(minutes({ width: shares.clientWidth, height: 190, tick, volumes: market.volumes, usual: market.usual, mine: now?.parts }));
      const marks = (market.news || []).filter(([at]) => at <= tick).map(([at, way]) => ({ at, text: way === "up" ? "News ▲" : "News ▼" }));
      price.replaceChildren(plot({ width: price.clientWidth, height: 200, tick, marks, unit: (value) => `${value}¢`, when: (at) => `Minute ${at}`, name: "Price, with your trades",
        lines: [["price", market.mids], ...(closed ? [["usual", market.mids.map(() => market.average)]] : [])],
        trades: done.map((trade) => ({ ...trade, reason: trade.pushed ? `You pushed the price by ${trade.pushed}¢.` : "You didn't push the price." })) }));
      if (!now || !closed) {
        for (const box of [pieces, ways]) box.replaceChildren(el("p", { class: "quiet" }, now ? "Shown when the day is over." : "Shown once your code runs."));
        return;
      }
      pieces.replaceChildren(profitPieces(PIECES, now.split, now.profit));
      ways.replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, ""), ["Average price", "Pushing the price", "Timing", "Profit"].map((name) => el("th", { class: "num" }, name)))),
        el("tbody", {}, waysOf(data).map(([id, there]) => el("tr", { class: id === kind ? "live" : "" }, el("th", { scope: "row" }, NAMES[id]), el("td", { class: "num" }, `${there.paid.toFixed(1)}¢`),
          el("td", { class: "num" }, cents(there.split.push)), el("td", { class: "num" }, cents(there.split.timing)), el("td", { class: "num" }, cents(there.profit)))))),
      el("p", { class: "quiet", style: "margin-top:10px" }, `A client who ${buying ? "buys wants a low" : "sells wants a high"} average price. The day's average was ${market.average.toFixed(1)}¢, drawn as a dashed line above.`));
    },
  });
}

// One column a minute: what everybody else traded, with the player's shares on top.
function minutes({ width, height, tick, volumes, usual, mine }) {
  const pad = { left: 62, right: 10, top: 8, bottom: 22 };
  const most = Math.max(...volumes.map((size, at) => size + (mine?.[at] || 0)), ...usual) * 1.05;
  const wide = (width - pad.left - pad.right) / volumes.length;
  const y = (value) => pad.top + (1 - value / most) * (height - pad.top - pad.bottom);
  const chart = svg("svg", { width, height, viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": "Shares traded each minute, by you and by everybody else" });
  const step = most > 150 ? 50 : most > 60 ? 20 : 10;
  for (let value = 0; value < most; value += step) {
    chart.append(svg("line", { class: value ? "grid" : "zero", x1: pad.left, x2: width - pad.right, y1: y(value), y2: y(value) }), svg("text", { x: pad.left - 8, y: y(value) + 4, "text-anchor": "end" }, String(value)));
  }
  volumes.forEach((size, at) => {
    const x = pad.left + at * wide;
    if (at % 5 === 0) chart.append(svg("text", { x: x + wide / 2, y: height - 5, "text-anchor": "middle" }, `Min ${at}`));
    if (at <= tick) {
      const own = mine?.[at] || 0;
      chart.append(svg("rect", { class: "others", x: x + 2, width: wide - 4, y: y(size), height: y(0) - y(size), rx: 3 }, svg("title", {}, `Minute ${at}: everybody else traded ${size}`)));
      if (own) chart.append(svg("rect", { class: "own", x: x + 2, width: wide - 4, y: y(size + own) - 2, height: y(0) - y(own), rx: 3 }, svg("title", {}, `Minute ${at}: you traded ${own}`)));
    }
    chart.append(svg("line", { class: "usual", x1: x + 1, x2: x + wide - 1, y1: y(usual[at]), y2: y(usual[at]) }));
  });
  return chart;
}
