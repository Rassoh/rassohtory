// The Two exchanges page: the same stock in two places, and the moments when their prices cross.

import { el, cents, plural, svg } from "./ui.js";
import { chartBox, panel, profitPieces, showJob } from "./job.js";
import { plot } from "./chart.js";

const PIECES = [
  ["both", "Both orders traded", "You bought on one exchange, sold on the other and paid two fees."],
  ["one", "Only one order traded", "You had shares you didn't want, or owed some, and got rid of them at once at the best price there was."],
];
const ENDED = { both: "Both traded", one: "Only one traded", none: "Both too late", late: "The market closed first", beaten: "Somebody was faster" };
const VENUES = { AB: ["A", "B"], BA: ["B", "A"] };
const SEEN = 80;          // ms in the close-up
const way = (gap) => `Buy on ${VENUES[gap.direction][0]}, sell on ${VENUES[gap.direction][1]}`;

export function showCrosses(page, path) {
  const board = el("div", { class: "venues" });
  const close = chartBox();
  const day = chartBox();
  const equity = chartBox();
  const pieces = el("div");
  const tape = el("div", { class: "tape" });
  const summary = el("div");
  let firms = {};       // names of the ones that can race for the same gaps

  return showJob(page, path, {
    name: "crosses",
    speeds: { "10 ms a second": 10, "40 ms a second": 40, "150 ms a second": 150 },
    how: { title: "How trading on two exchanges works", steps: ({ facts }) => [
      "The same stock trades on exchange A and exchange B, and each has its own bid and ask. Most of the time they agree. But sometimes one is a little late, or somebody trades so much in one place that the price there is pushed away.",
      `For a few ms, you can then buy on one for less than the other pays. Your scanner from Training finds these gaps, with the fee of ${facts.fee}¢ a share taken off twice.`,
      `To use a gap, the desk sends two orders for ${facts.shares} shares each, one to each exchange. They take a few ms to arrive, and each one only trades if its price is still there.`,
      "If both trade, the difference is yours. If only one does, you're left with shares you never wanted, or you owe some. The desk gets rid of them at once, and that usually costs money."] },
    ways: ({ uses: [scanner] }) => [{ kind: "house", name: "Every gap", symbol: "bank", panel: el("div", { class: "tab-body" },
      el("p", {}, "The desk's own rule: send both orders the moment your scanner sees a gap, every time."),
      el("p", {}, el("a", { href: `#/unit/${scanner.unit}/${scanner.step}` }, `Your scanner: ${scanner.problem}`)),
      el("p", { class: "quiet" }, "It doesn't ask how large the gap is, how it came about, or whether it will last until the orders arrive.")) }],
    mine: { name: "My code", entry: "chase", part: "chase", gets: "quote, direction, edge, age", blank: "Write chase, then run it. It's asked about each gap, once a ms, until it says True or the gap is gone." },
    inputs: { history: "a list of every quote so far today, the latest one last", time: "how many ms the market has been open, from 0 to 399", news: "`\"up\"` or `\"down\"` for 30 ms after a headline, otherwise `None`" },
    small: "Prices are made up. When nobody races you, there are always enough shares at each price. Results say nothing about real profits.",
    build(info, again) {
      firms = Object.assign({}, ...info.streets.map((street) => street.firms));
      // Once a round for two exchanges is open, its firms can take part in practice too.
      const race = el("select", {}, el("option", { value: "" }, "Nobody"), info.streets.map((item) => el("option", { value: item.id, selected: item.id === again?.street }, `Firms from “${item.title}”`)));
      return {
        controls: info.streets.length ? { street: { name: "Against you", box: race, read: () => race.value || null } } : {},
        side: [
          panel(null, board),
          panel(`The last ${SEEN} ms`, el("div", { class: "legend" }, el("span", {}, el("i", { class: "key box a" }), "A, from bid to ask"), el("span", {}, el("i", { class: "key box b" }), "B, from bid to ask"),
            el("span", {}, el("i", { class: "key box gap" }), "A gap your scanner found"), el("span", {}, "● Your order traded"), el("span", { class: "caught" }, "○ Too late")), close),
          panel("The whole day", day), panel("Profit so far", equity)],
        lower: [el("div", { class: "desk-lower" }, panel("Where the profit comes from", pieces), panel("What a faster desk would be worth", summary)), panel("Every gap of the day", tape)],
      };
    },
    draw(data, now, tick, { closed, kind }) {
      const { market, gaps = [] } = data;
      const goes = now ? now.goes : [];
      const open = gaps.filter((gap) => gap.at <= tick && tick < gap.at + gap.lasted);
      board.replaceChildren(...drawBoard(market.quotes, tick, open));
      close.replaceChildren(closeUp({ width: close.clientWidth, height: 230, tick, quotes: market.quotes, gaps, goes }));
      const marks = (market.news || []).filter(([at]) => at <= tick).map(([at, move]) => ({ at, text: move === "up" ? "News ▲" : "News ▼" }));
      day.replaceChildren(plot({ width: day.clientWidth, height: 150, tick, marks, unit: (value) => `${value}¢`, name: "The middle price on both exchanges",
        lines: [["average", market.quotes.map((quote) => (quote[0] + quote[1]) / 2)], ["weighted", market.quotes.map((quote) => (quote[2] + quote[3]) / 2)]] }));
      if (!now) {
        for (const box of [equity, pieces, tape, summary]) box.replaceChildren(el("p", { class: "quiet" }, "Shown once your code runs."));
        return;
      }
      equity.replaceChildren(plot({ width: equity.clientWidth, height: 120, tick, zero: true, unit: cents, name: "Profit so far", lines: [["profit", now.equity]] }));
      drawGaps(tape, gaps, goes, tick, closed);
      if (!closed) {
        for (const box of [pieces, summary]) box.replaceChildren(el("p", { class: "quiet" }, "Shown when the market closes."));
        return;
      }
      const { both, one, none, late, beaten, left } = now.count;
      pieces.replaceChildren(profitPieces(PIECES, now.split, now.profit),
        el("p", { class: "quiet", style: "margin-top:10px" }, `Your scanner found ${plural(gaps.length, "gap")} and you left ${left} alone. Both orders traded: ${both}. Only one: ${one}. Neither: ${none + late}.${now.rivals ? ` Taken by somebody faster: ${beaten}.` : ""}`),
        now.rivals ? el("p", { style: "margin-top:10px" }, "The other firms: ", Object.entries(now.rivals).sort((a, b) => b[1] - a[1]).map(([firm, made]) => `${firms[firm]} ${cents(made)}`).join(", "), ".") : "");
      drawSetups(summary, data, kind);
    },
  });
}

// The two exchanges side by side, and what the scanner says about them right now.
function drawBoard(quotes, tick, open) {
  const now = quotes[tick];
  const before = quotes[Math.max(0, tick - 1)];
  const side = (name, at, key) => el("div", { class: `venue ${key}` }, el("b", {}, `Exchange ${name}`),
    el("dl", {}, [["Bid", at], ["Ask", at + 1]].map(([title, place]) => el("div", { class: now[place] !== before[place] ? "moved" : "" }, el("dt", {}, title), el("dd", {}, `${now[place]}¢`)))));
  return [side("A", 0, "a"), side("B", 2, "b"),
    el("p", { class: open.length ? "gap-now" : "quiet" }, open.length ? `${way(open[0])}. Seen for ${tick - open[0].at + 1} ms.` : "No gap right now.")];
}

// Each exchange as a band from its bid to its ask. When one band is clear of the other, the space between is the gap.
function closeUp({ width, height, tick, quotes, gaps, goes }) {
  const pad = { left: 62, right: 10, top: 14, bottom: 22 };
  const from = Math.max(0, tick - SEEN + 1);
  const shown = quotes.slice(from, tick + 1);
  let low = Math.min(...shown.map((quote) => Math.min(quote[0], quote[2])));
  let high = Math.max(...shown.map((quote) => Math.max(quote[1], quote[3])));
  if (high - low < 16) { const more = (16 - high + low) / 2; low -= more; high += more; }
  const wide = Math.max(0, width - pad.left - pad.right) / SEEN;
  const x = (at) => pad.left + (at - from) * wide;
  const y = (value) => pad.top + (1 - (value - low) / (high - low)) * (height - pad.top - pad.bottom);
  const chart = svg("svg", { width, height, viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `Bids and asks on both exchanges from ${from} to ${tick} ms` });
  const step = [1, 2, 5, 10, 20, 50].find((size) => (high - low) / size <= 6) || 100;
  for (let value = Math.ceil(low / step) * step; value <= high; value += step) {
    chart.append(svg("line", { class: "grid", x1: pad.left, x2: width - pad.right, y1: y(value), y2: y(value) }), svg("text", { x: pad.left - 8, y: y(value) + 4, "text-anchor": "end" }, `${value}¢`));
  }
  for (let at = Math.ceil(from / 20) * 20; at < from + SEEN; at += 20) chart.append(svg("text", { x: x(at), y: height - 5, "text-anchor": at === from ? "start" : "middle" }, `${at} ms`));
  for (const gap of gaps) {
    for (let at = Math.max(from, gap.at); at <= Math.min(tick, gap.at + gap.lasted - 1); at += 1) {
      const [buy, sell] = gap.direction === "AB" ? [quotes[at][1], quotes[at][2]] : [quotes[at][3], quotes[at][0]];
      chart.append(svg("rect", { class: "gap", x: x(at), width: wide + 0.4, y: y(sell), height: Math.max(1, y(buy) - y(sell)) }, svg("title", {}, `${at} ms: ${way(gap)}, ${sell - buy}¢ apart before fees`)));
    }
  }
  for (const [name, bid] of [["a", 0], ["b", 2]]) {
    // One step for each ms: along the asks, then back along the bids.
    const top = shown.map((quote, at) => `${x(from + at).toFixed(1)},${y(quote[bid + 1]).toFixed(1)} ${x(from + at + 1).toFixed(1)},${y(quote[bid + 1]).toFixed(1)}`);
    const back = shown.map((quote, at) => `${x(from + at + 1).toFixed(1)},${y(quote[bid]).toFixed(1)} ${x(from + at).toFixed(1)},${y(quote[bid]).toFixed(1)}`).reverse();
    chart.append(svg("polygon", { class: `band ${name}`, points: [...top, ...back].join(" ") }));
  }
  for (const go of goes) {
    if (go.arrives > tick || go.arrives < from) continue;
    const { direction } = gaps[go.gap];
    const at = quotes[go.arrives];
    for (const [venue, price, word] of [[VENUES[direction][0], go.buy, "bought"], [VENUES[direction][1], go.sell, "sold"]]) {
      const there = price ?? (venue === "A" ? at[word === "bought" ? 1 : 0] : at[word === "bought" ? 3 : 2]);
      chart.append(svg("circle", { class: `arrival ${price === null ? "missed" : ""}`, cx: x(go.arrives) + wide / 2, cy: y(there), r: 4.5 },
        svg("title", {}, price === null ? `${go.arrives} ms, on ${venue}: too late, the price had gone` : `${go.arrives} ms, on ${venue}: ${word} at ${price}¢`)));
    }
  }
  return chart;
}

function drawGaps(box, gaps, goes, tick, closed) {
  const seen = gaps.map((gap, number) => ({ ...gap, go: goes.find((go) => go.gap === number) })).filter((gap) => gap.at <= tick);
  if (!seen.length) { box.replaceChildren(el("p", { class: "quiet" }, "No gap so far.")); return; }
  const over = (gap) => closed || gap.at + gap.lasted <= tick;
  box.replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, ["Seen at", "Gap", "Net edge", "Lasted", "You sent orders", "What happened", "Profit"].map((name, at) => el("th", { class: at === 6 ? "num" : "" }, name)))),
    el("tbody", {}, seen.reverse().map((gap) => {
      const { go } = gap;
      const sent = go && go.tick <= tick;
      const arrived = sent && (go.arrives <= tick || closed);
      return el("tr", { class: arrived && go.got === "one" ? "caught" : "" }, el("td", {}, `${gap.at} ms`), el("td", {}, way(gap)), el("td", {}, `${gap.edge}¢`), el("td", {}, over(gap) ? `${gap.lasted} ms` : "Still there"),
        el("td", {}, sent ? (go.age ? `After ${go.age} ms` : "At once") : over(gap) ? "No" : "Not yet"), el("td", {}, arrived ? ENDED[go.got] : sent ? "On their way" : "–"),
        el("td", { class: "num" }, arrived && go.profit ? cents(go.profit) : "–"));
    }))));
}

function drawSetups(box, data, kind) {
  const named = ({ rack, link }) => (link ? "Server rack and microwave link" : rack ? "Server rack" : "Neither");
  box.replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Same code, with"), ["Delay", "Both", "Only one", "Profit"].map((name) => el("th", { class: "num" }, name)))),
    el("tbody", {}, data.setups.map((option) => {
      const there = data.results[option.delay][kind];
      const live = option.delay === data.delay;
      return el("tr", { class: live ? "live" : "" }, el("th", { scope: "row" }, named(option), live && " (you)"), el("td", { class: "num" }, `${option.delay} ms`), el("td", { class: "num" }, there.count.both), el("td", { class: "num" }, there.count.one), el("td", { class: "num" }, cents(there.profit)));
    }))),
  el("p", { class: "quiet", style: "margin-top:10px" }, "The delay is the trip to the exchange, plus 1 ms for the exchange itself. Hardware shortens the trip."));
}
