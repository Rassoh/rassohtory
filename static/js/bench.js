// Pieces the Trade page and the Quotes page share.

import { api, el, cents, label, tag } from "./ui.js";
import { refreshStanding } from "./main.js";
import { explain } from "./problems.js";
import { plot } from "./chart.js";

// What to say after a real day: its number, anything new about it and any goal it reached.
export function dayCard({ real, new_kinds: fresh, earned, days: known }) {
  const { day, kind } = real.at(-1);
  if (earned.length) refreshStanding();
  return el("div", { class: "card real" },
    el("div", { class: "row" }, tag(`Real day ${day}`, "green"), day > 5 && tag(known.find((item) => item.id === kind).title), el("span", { class: "quiet" }, "It's on your record."),
      el("a", { href: "#/desk/results" }, "See all your results")),
    fresh.map((item) => el("p", {}, el("b", {}, `Something new: a ${item.title.toLowerCase()}. `), item.about, " From now on, you'll meet one now and then, and you can practise on them too.")),
    earned.map((item) => el("p", { class: "good" }, `✓ Your account has reached $${item.goal / 100}. +${item.credits} credits`)));
}

// Everything the player's function can be given, by adding an input with that name.
export function moreInputs(inputs, about, name, gets = "bid, ask, line, position") {
  const all = Object.keys(about).filter((input) => input in inputs).map((input) => [input, inputs[input]]);
  const row = ([input, need]) => [el("dt", {}, el("code", {}, input)), el("dd", { class: need ? "quiet" : "" }, label(about[input]), need && `. Needs ${need}`, ".")];
  return el("details", { class: "inputs" }, el("summary", {}, `More that ${name} can ask for`),
    el("p", {}, label(`Add any of these names after \`${gets.split(", ").at(-1)}\`, for example \`def ${name}(${gets}, ${all[0][0]}):\`.`)),
    el("dl", {}, all.filter(([, need]) => !need).flatMap(row), all.filter(([, need]) => need).flatMap(row)));
}

// Every setup tested since the app was opened, by the markets it was tested on.
const tested = new Map();

// Two setups on the same markets: who did better, by how much, and whether that could be luck.
export function versus(rows, others) {
  const before = new Map(others.map((row) => [row.seed, row.profit]));
  const gaps = rows.filter((row) => before.has(row.seed)).map((row) => ({ seed: row.seed, gap: row.profit - before.get(row.seed) }));
  const average = gaps.reduce((sum, { gap }) => sum + gap, 0) / gaps.length;
  const spread = Math.sqrt(gaps.reduce((sum, { gap }) => sum + (gap - average) ** 2, 0) / Math.max(1, gaps.length - 1));
  // How large the average is next to what luck alone would usually make it.
  const strength = spread ? (Math.abs(average) * Math.sqrt(gaps.length)) / spread : average ? Infinity : 0;
  return { gaps, average, better: gaps.filter(({ gap }) => gap > 0).length, worse: gaps.filter(({ gap }) => gap < 0).length, strength };
}

// What to call a setup next to another one: whose code it is, and only the details that differ.
const unlike = (item, other) => [item.who, ...item.details.filter((detail) => !other.details.includes(detail))].join(", ");

function compared(now, earlier) {
  const pick = el("select", { "aria-label": "Compare with" }, earlier.map((item, at) => el("option", { value: at }, unlike(item, now))));
  const out = el("div");
  function draw() {
    const other = earlier[pick.value];
    const { gaps, average, better, worse, strength } = versus(now.rows, other.rows);
    const top = Math.max(1, ...gaps.map(({ gap }) => Math.abs(gap)));
    const round = Math.round(average);
    out.replaceChildren(...(better + worse ? [
      el("div", { class: "bars", role: "img", "aria-label": `The difference on each market: ${gaps.map(({ gap }) => cents(gap)).join(", ")}` },
        gaps.map(({ seed, gap }) => el("i", { class: gap < 0 ? "loss" : "", title: `Market ${seed}: ${cents(gap)}` }, el("b", { style: `--h:${(100 * Math.abs(gap)) / top}%` })))),
      el("p", {}, `${unlike(now, other)} did better on ${better} and worse on ${worse} of the ${gaps.length} markets. On average it made `, el("b", {}, round ? `${Math.abs(round)}¢ ${round > 0 ? "more" : "less"}` : "the same"), ". ",
        strength > 2.5 ? "That's hard to explain by luck." : strength > 1.5 ? "That may be more than luck, but it isn't certain." : "A difference like that could easily be luck.")]
      : [el("p", {}, "The two made exactly the same on every market.")]));
  }
  pick.addEventListener("change", draw);
  draw();
  return el("div", { class: "versus" }, el("h3", {}, "Against an earlier test"), el("div", { class: "row" }, el("label", { class: "field" }, "Compare with ", pick)), out,
    el("p", { class: "quiet" }, "Both traded the same markets, so an easy or a hard market counts for both. Each bar is one market: up means this test did better."));
}

// The panel that tries the same setup with every window. `days()` lists the kinds of day met so far, and `use(size)` puts one of them on the desk.
export function everyWindow({ kind, days, starter, editor, keeper, setup, use }) {
  const out = el("div", { class: "windows", "aria-live": "polite" });
  const button = el("button", { onclick: test }, "Try eleven windows");
  let request = 0;

  async function test() {
    const current = ++request;
    if (kind() === "mine" && editor.getValue() === starter) { out.replaceChildren(el("p", { class: "warn" }, "Write your own code first.")); return; }
    button.disabled = true;
    out.replaceChildren(el("p", { class: "quiet" }, "Trading 40 markets with each window…"));
    try {
      if (kind() === "mine") await keeper.save();
      const sent = setup();
      const reply = await api("/api/desk/windows", sent);
      if (current !== request) return;
      if (sent.code !== undefined) keeper.saved = sent.code;
      if (reply.problem) { out.replaceChildren(el("p", { class: "warn" }, explain(reply.problem))); return; }
      draw(reply, days().length > 1 && days().find((day) => day.id === sent.day).title.toLowerCase());
    } catch (error) { if (current === request) out.replaceChildren(el("p", { class: "warn" }, error.message)); } finally { button.disabled = false; }
  }

  function draw({ rows, each }, sort) {
    const best = (name) => rows.reduce((top, row) => (row[name] > top[name] ? row : top));
    const [picked, later] = [best("tried"), best("aside")];
    if (rows.every((row) => row.tried === rows[0].tried && row.aside === rows[0].aside)) {
      out.replaceChildren(el("p", {}, label("Every window made the same, so the window changes nothing here. Does your code use `line`?")));
      return;
    }
    const lost = picked.tried - picked.aside;
    const chart = el("div", { class: "desk-chart" });
    out.replaceChildren(el("div", { class: "legend" }, el("span", {}, el("i", { class: "key tried" }), `${each} markets`), el("span", {}, el("i", { class: "key aside" }), `${each} others, kept aside`)), chart,
      el("p", {}, `On the first ${each} markets, a window of `, el("b", {}, picked.size), ` did best, with ${cents(picked.tried)} a market. On the ${each} others, the same window made ${cents(picked.aside)}. `,
        lost > 0 ? "Some of that gap is just other markets. But when you pick the best of many, part of its lead is always luck, and luck doesn't come along to new markets."
          : "This time it held up. Often it doesn't, because part of the lead of whatever did best is luck."),
      picked === later ? el("p", {}, "It was also the best one there, which is a good sign.") : el("p", {}, `There, ${later.size} did best. If the two lines have the same shape, trust the shape more than either top.`),
      sort ? el("p", {}, `Every one of these was a ${sort}. Another kind of day may want another window, and you can't choose which kind a real day will be.`) : "",
      el("div", { class: "row" }, el("button", { onclick: () => use(picked.size) }, `Use a window of ${picked.size}`)));
    chart.replaceChildren(plot({ width: chart.clientWidth, height: 230, tick: rows.length, lines: [["aside", rows.map((row) => row.aside)], ["tried", rows.map((row) => row.tried)]], zero: true, unit: cents,
      dots: true, when: (at) => String(rows[at].size), name: "Average profit with each window" }));
  }

  return {
    clear() { request += 1; out.replaceChildren(); },
    panel: el("section", { class: "panel" }, el("h2", {}, "Which window is best?"),
      el("p", { class: "quiet" }, "This trades your setup with eleven windows, from 5 to 100 prices. Each trades 20 markets, and then 20 others that had no say in the choice."),
      out, el("div", { class: "row", style: "margin-top:12px" }, button)),
  };
}

// The panel that tries one setup on many markets. `setup()` is what to send, `kind()` whose code
// trades, and `called()` what to call a setup that isn't the player's own code.
export function skillOrLuck({ info, kind, called, starter, editor, keeper, setup }) {
  const { bonus, markets } = info;
  const out = el("div", { "aria-live": "polite" });
  const button = el("button", { onclick: test }, `Test on ${markets} other markets`);
  let request = 0;

  async function test() {
    const current = ++request;
    if (kind() === "mine" && editor.getValue() === starter) { out.replaceChildren(el("p", { class: "warn" }, "Write your own code first.")); return; }
    button.disabled = true;
    out.replaceChildren(el("p", { class: "quiet" }, `Running ${markets} markets…`));
    try {
      if (kind() === "mine") await keeper.save();
      const sent = setup();
      const reply = await api("/api/desk/markets", sent);
      if (current !== request) return;
      if (sent.code !== undefined) keeper.saved = sent.code;
      if (reply.problem) { out.replaceChildren(el("p", { class: "warn" }, explain(reply.problem))); return; }
      const where = [sent.job || "trade", sent.product, sent.day, sent.street || ""].join("/");
      const now = { who: reply.version ? `Version ${reply.version}` : called(), details: reply.details || [], rows: reply.rows };
      const same = (item) => item.who === now.who && item.details.join() === now.details.join();
      const earlier = (tested.get(where) || []).filter((item) => !same(item));
      tested.set(where, [now, ...earlier].slice(0, 12));
      const top = Math.max(1, ...reply.rows.map((row) => Math.abs(row.profit)));
      const total = reply.rows.reduce((sum, row) => sum + row.profit, 0);
      out.replaceChildren(
        el("div", { class: "bars", role: "img", "aria-label": `Profit on each market: ${reply.rows.map((row) => cents(row.profit)).join(", ")}` },
          reply.rows.map((row) => el("i", { class: row.profit < 0 ? "loss" : "", title: `Market ${row.seed}: ${cents(row.profit)}` },
            el("b", { style: `--h:${(100 * Math.abs(row.profit)) / top}%` })))),
        el("p", {}, `Made money on ${reply.wins} of ${reply.rows.length} markets. Average ${cents(Math.round(total / reply.rows.length))} each.`),
        reply.bonus ? el("p", { class: "good" }, `✓ That holds up. +${reply.bonus} credits`) : "",
        earlier.length ? compared(now, earlier) : el("p", { class: "quiet" }, "Change something and test again, and you'll see the two side by side."));
      if (reply.bonus) refreshStanding();
    } catch (error) { if (current === request) out.replaceChildren(el("p", { class: "warn" }, error.message)); } finally { button.disabled = false; }
  }

  return {
    clear() { request += 1; out.replaceChildren(); },
    panel: el("section", { class: "panel" }, el("h2", {}, "Is it skill or luck?"),
      el("p", { class: "quiet" }, `One good market proves little. This runs the same setup on ${markets} markets you haven't been looking at.`,
        bonus.won ? "" : ` The first time your own code profits on ${bonus.wins} of ${markets > 20 ? "the first 20" : "them"}, you get ${bonus.credits} credits.`),
      out, el("div", { class: "row", style: "margin-top:12px" }, button)),
  };
}
