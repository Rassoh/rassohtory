// A guided walkthrough of the Desk. It follows one scripted trade from price to profit.
// The numbers come from static/desk-example.json, so the words always match the boxes.

import { api, cents, el, markdown } from "./ui.js";

const SEEN = "aegis-desk-walkthrough";
export const tourSeen = () => localStorage.getItem(SEEN) !== null;
export const loadExample = () => api("/static/desk-example.json");

// Each step names the parts to light up and the moment in the example to play up to.
function steps(example, { margin, built, problem }) {
  const { market, delay, results } = example;
  const { trades, equity, profit, slippage } = results[delay].house;
  const [buy, sell] = trades;
  const fastest = Math.min(...Object.keys(results).map(Number));
  const worth = example.line[0];
  const cheap = worth - market.asks[buy.sent];
  return [
    { title: "Let's follow one trade", tick: 0, light: [], next: "Start",
      text: `This desk is a program that buys and sells shares on its own. In Training you write its parts. Here you watch them work.

The company is made up. It's called AXQ, and one share costs about $100. This takes about two minutes, and you don't need to know anything about trading.` },
    { title: "There are always two prices", tick: 0, light: ["feed"],
      text: `Right now someone will buy a share from you for **${market.bids[0]}**, and someone else will sell you one for **${market.asks[0]}**. Prices are in cents, so both are about $100.

The lower price is called the **bid** and the higher one the **ask**. You always buy at the higher price and sell at the lower one.` },
    { title: "Prices keep moving", tick: 8, light: ["feed", "chart"],
      text: `The grey line on the chart is the middle of those two prices.

A new pair arrives every millisecond, which is a thousandth of a second. Here it's slowed right down so you can follow it.` },
    { title: "What is a share really worth?", tick: 8, light: ["line", "chart"], line: true,
      text: `Prices jump around, so the desk needs its own idea of a fair price. That's the blue line.

Your code will draw this line. For this example it's a stand-in that always says **${worth}**.` },
    { title: "The price drops, so the desk wants to buy", tick: buy.sent, light: ["feed", "brain", "chart"], line: true,
      text: `You can now buy a share for **${buy.seen}**, but the line says it's worth ${worth}. That's ${cheap}¢ too cheap.

The strategy is the rule that decides what to do. This one says: if a share is at least ${margin}¢ too cheap, own one. So it sends an order to buy.` },
    { title: "The order takes time to arrive", tick: buy.sent + 2, light: ["gateway", "chart"], line: true,
      text: `The order has to reach the exchange, which is where trades happen. On a new desk that takes **${delay} ms**.

You don't own anything yet, and the price keeps moving while you wait.` },
    { title: "You bought one share", tick: buy.tick, light: ["bank", "chart"], line: true,
      text: `The order arrived, but the price had gone up. You saw ${buy.seen} and paid **${buy.price}**, so waiting cost you ${buy.slippage}¢. The ▲ on the chart marks it.

If you sold straight away you'd get the lower price, ${market.bids[buy.tick]}. That's why the box says **${cents(equity[buy.tick])}**. Every trade starts a little behind.` },
    { title: "The price comes back up", tick: sell.sent, light: ["feed", "brain", "chart"], line: true,
      text: `You can now sell for **${sell.seen}**, and the line says a share is worth ${worth}. It isn't cheap any more.

So the strategy decides to hold none, and sends an order to sell.` },
    { title: `You made ${profit}¢`, tick: sell.tick, light: ["bank", "chart", "money"], line: true,
      text: `You bought at ${buy.price} and sold at ${sell.price}. The difference, **${cents(profit)}**, is your profit. The green line shows it changing along the way.

It doesn't always work. If the price had kept falling, you'd have sold for less than you paid and lost money.` },
    { title: "Speed is worth money", tick: market.mids.length - 1, light: ["gateway"], line: true,
      text: `The desk saw a chance to make ${profit + slippage}¢ but only got ${profit}¢. The other ${slippage}¢ was lost while the two orders travelled.

Faster code cuts the wait, and so does the server rack in Upgrades. With both, this same trade makes **${cents(results[fastest].house.profit)}**.` },
    { title: "It works the other way round too", tick: market.mids.length - 1, light: ["brain", "bank"], line: true,
      text: `When a share looks too expensive, the desk sells first and buys it back later. If the price falls in between, that makes money too.

Selling a share you don't own yet is called going **short**, so these boxes will sometimes say “Short 1”.` },
    { title: "Now it's your desk", tick: market.mids.length - 1, light: ["feed", "line", "brain", "gateway", "bank"], line: true,
      text: `${built ? "Your own line is in the second box, so your desk can trade. Watch the same five boxes when it plays."
        : `Your desk has no line yet, so for now it can only watch prices. Pass “${problem}” in Training and your code fills the second box.`}

Later you can also write the strategy yourself, under **My strategy**. To see this again, press **How this works** at the top.` },
  ];
}

// `show` moves the example to a tick, playing forwards if it is told where `from`, `parts` are the boxes to light up, and `finish` gives the desk back.
export function walkthrough({ example, facts, parts, show, finish, buildLink }) {
  const list = steps(example, facts);
  let at = 0;
  const count = el("span", { class: "quiet" });
  const bar = el("i");
  const heading = el("h2", { id: "tour-title" });
  const text = el("div");
  const back = el("button", { onclick: () => go(at - 1) }, "Back");
  const next = el("button", { class: "primary", onclick: () => (at === list.length - 1 ? close() : go(at + 1)) });
  const skip = el("button", { class: "quiet-button", onclick: close }, "Skip");
  const build = !facts.built && buildLink && el("a", { class: "button primary", href: buildLink, onclick: remember }, "Build your line");
  const card = el("section", { class: "card tour", role: "dialog", "aria-labelledby": "tour-title", onkeydown: (event) => {
    if (event.key === "Escape") close();
    if (event.key === "ArrowRight" && at < list.length - 1) go(at + 1);
    if (event.key === "ArrowLeft" && at > 0) go(at - 1);
  } }, el("div", { class: "row" }, count, skip), el("div", { class: "bar" }, bar),
  el("div", { class: "tour-text", "aria-live": "polite" }, heading, text), el("div", { class: "row" }, back, build, next));

  function remember() { localStorage.setItem(SEEN, "done"); }
  function close() { remember(); finish(); }
  function go(to) {
    const from = to === at + 1 ? list[at].tick : null;   // play forwards, but jump back
    at = to;
    const step = list[at];
    const end = at === list.length - 1;
    count.textContent = `${at + 1} of ${list.length}`;
    bar.style.width = `${(100 * (at + 1)) / list.length}%`;
    heading.textContent = step.title;
    text.replaceChildren(markdown(step.text));
    back.hidden = at === 0;
    skip.hidden = end;
    next.textContent = end ? (facts.built ? "Start trading" : "Look around") : step.next || "Next";
    next.classList.toggle("primary", !(end && build));
    if (build) build.hidden = !end;
    for (const [name, part] of Object.entries(parts)) part.classList.toggle("lit", step.light.includes(name));
    show(step.tick, { line: Boolean(step.line), from });
  }
  return { card, begin: () => { go(0); next.focus({ preventScroll: true }); } };
}
