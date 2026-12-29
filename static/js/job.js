// The shared frame for the desk's other jobs: making a market, client orders, options and two exchanges.
// It has the controls, the code editor, practice, real days and playback. Each job's own
// page says what to draw and what to explain.

import { api, el, cents, shortcut, tag, toast } from "./ui.js";
import { refreshStanding } from "./main.js";
import { deskHead, deskNav } from "./desk.js";
import { dayCard, moreInputs, skillOrLuck } from "./bench.js";
import { BROKEN, explain } from "./problems.js";
import { autosave, makeEditor, swapIn, tabbed, unsaved, versionList } from "./editor.js";

const TOLD = {
  memory: "a dictionary that's empty every morning. Whatever you put in it is still there the next time",
};

// `job` is what the page brings along:
//   name       its name on the server, and its section on the Desk
//   how        { title, steps } explaining the job the first time
//   ways       the tabs before the player's own: { kind, name, symbol, panel }
//   mine       { name, entry, part, blank } for the player's function
//   inputs     what each extra input is
//   controls   more controls, as elements with a `value`, by the name to send them under
//   speeds     playback speeds, by name
//   build(info)             makes the panels: { side, lower }
//   draw(data, now, tick)   fills them in, where `now` is the chosen result or undefined
export async function showJob(page, [wanted, first, ...rest], job) {
  const info = await api(`/api/desk/job/${job.name}`);
  refreshStanding(info.game);
  const { strategy, inputs } = info;
  const again = wanted === "day" ? (await api("/api/desk/results")).days.find((item) => item.day === Number(first) && item.job === job.name)
    : wanted === "look" ? { product: first, kind: rest[0], seed: Number(rest[1]), street: rest[2] } : null;     // a day from a round
  const head = deskHead(info, job.name);
  const { side, lower, controls = {} } = job.build(info, again);
  const ways = job.ways(info).filter(Boolean);
  let kind = ways[0].kind;
  let data = null;
  let tick = 0;
  let timer = null;
  let request = 0;
  let history = strategy.history;
  let kinds = info.days;
  const last = () => data.market.mids.length - 1;
  const result = () => data?.results[data.delay]?.[kind];

  // ----- controls -----

  const seed = el("input", { type: "number", min: 0, max: 2147483647, value: again?.seed ?? 42 });
  const product = el("select", {}, info.products.map((item) => el("option", { value: item.id, disabled: !item.owned, selected: item.id === again?.product }, item.owned ? item.id : `${item.id} (needs ${item.need})`)));
  const day = el("select");
  const dayBox = el("label", {}, "Kind of day ", day);
  const drawKinds = () => {
    day.replaceChildren(...kinds.map((item) => el("option", { value: item.id, selected: item.id === (day.value || again?.kind) }, item.title)));
    dayBox.hidden = kinds.length < 2;
  };
  drawKinds();
  const speeds = Object.entries(job.speeds);
  const speed = el("select", {}, speeds.map(([name, value], at) => el("option", { value, selected: at === 1 }, name)));
  const play = el("button", { class: "primary", onclick: () => (timer ? stop() : start()) }, "Play");
  for (const box of [seed, product, day, ...Object.values(controls).map((item) => item.box)]) box.addEventListener("change", () => load());
  speed.addEventListener("change", () => { if (timer) start(); });
  const week = el("button", { hidden: info.days_traded < 3, onclick: () => load(5) }, "Trade 5");
  const bar = el("section", { class: "card desk-bar" }, play,
    el("button", { onclick: () => { if (data) { tick = last(); stop(); draw(); } } }, "Skip to close"),
    el("label", {}, "Stock ", product), Object.values(controls).map((item) => el("label", {}, `${item.name} `, item.box)), el("label", {}, "Market ", seed),
    el("button", { onclick: () => { seed.value = Number(seed.value) + 1; load(); } }, "Next market"), dayBox, el("label", {}, "Playback ", speed),
    el("span", { class: "row push" }, el("button", { class: "go", onclick: () => load(1), title: "A market nobody has seen, traded once and put on your record" }, "Trade a real day"), week));

  // ----- how it works, open until it's been read -----

  const fresh = !info.seen.includes(job.name);
  const how = el("details", { class: "card how", open: fresh }, el("summary", {}, job.how.title), el("ol", {}, job.how.steps(info).map((step) => el("li", {}, step))),
    el("div", { class: "row" }, el("button", { onclick: () => { how.open = false; } }, "Got it")));
  if (fresh) how.addEventListener("toggle", () => { if (!how.open) api("/api/desk/seen", { name: job.name }).catch(() => {}); }, { once: false });

  // ----- left: who does it -----

  const { mine } = job;
  const status = el("span", { class: "quiet" }, "Saved");
  const holder = el("div", { class: "editor" });
  const message = el("div", { class: "results", "aria-live": "polite", style: "flex:0 1 auto;max-height:40%" });
  const run = el("button", { class: "go", onclick: () => load() }, "Run on this market");
  const own = el("div", { class: "strategy" }, el("div", { class: "toolbar" }, el("code", {}, mine.entry), status), holder,
    el("div", { class: "toolbar" }, el("span", { class: "quiet" }, `${shortcut("Return")} runs it`), run), moreInputs(inputs, { ...job.inputs, ...TOLD }, mine.entry, mine.gets), message);
  const versions = el("div", { class: "tab-body" });
  const editor = makeEditor(holder, unsaved(job.name) ?? strategy.code, { run: () => load(), submit: () => load(), leaveTo: () => run, name: `${mine.name} editor` });
  const keeper = autosave(editor, { key: job.name, path: `/api/desk/draft/${job.name}`, saved: strategy.saved, starter: strategy.starter, status });
  const describe = (entry) => (entry.event === "replaced" ? "Kept before a change" : entry.status === "ok" ? `Market ${entry.market}: ${cents(entry.profit)}` : (BROKEN[entry.status] || entry.status));
  const drawVersions = () => versions.replaceChildren(...versionList(history, describe, async (version) => {
    try {
      await swapIn(editor, keeper, version, `/api/desk/version/${job.name}/${version}`);
      history = (await api(`/api/desk/job/${job.name}`)).strategy.history;
      tabs.show(mine.name);
    } catch (error) { toast(error.message); }
  }));
  let ready = false;   // the tabs open once before the page is on screen
  const choose = (next) => { if (kind !== next) { kind = next; stop(); data = null; load(); } };
  const tabs = tabbed([
    ...ways.map((way) => ({ ...way, onshow: () => ready && choose(way.kind) })),
    { name: mine.name, symbol: "brain", panel: own, onshow: () => { editor.refresh(); if (ready) choose("mine"); } },
    { name: "Versions", symbol: "versions", panel: versions, onshow: drawVersions },
  ]);

  // ----- the page -----

  const notice = el("div", { class: "notice", "aria-live": "polite" });
  const luck = skillOrLuck({ info, kind: () => kind, called: () => ways.find((way) => way.kind === kind).name, starter: strategy.starter, editor, keeper, setup: () => setup() });
  page.replaceChildren(head, how, bar, notice,
    el("div", { class: "desk-main" }, el("section", { class: "pane" }, tabs.bar, ways.map((way) => way.panel), own, versions), el("div", { class: "desk-side" }, side)),
    ...lower, luck.panel, el("p", { class: "quiet" }, job.small));
  tabs.show(ways[0].name);
  ready = true;
  editor.refresh();

  // ----- running and playing -----

  const setup = () => ({ job: job.name, product: product.value, size: 20, tool: null, strategy: kind, day: day.value,
    ...Object.fromEntries(Object.entries(controls).map(([name, item]) => [name, item.read()])),
    ...(kind === "mine" ? { code: editor.getValue(), based_on: keeper.saved } : {}) });

  // Plays the practice market in the controls, or with `days`, the next real ones.
  async function load(days = 0) {
    const current = ++request;
    stop();
    luck.clear();
    const written = editor.getValue() !== strategy.starter;
    if (kind === "mine") await keeper.save();
    const sent = setup();
    if (kind === "mine" && !written) sent.strategy = "house";
    if (days) delete sent.street;       // on a real day the desk stands alone
    try {
      if (days && kind === "mine" && !written) throw new Error("Write your own code first, or use the desk's.");
      const reply = await api(...(days ? ["/api/desk/day", { ...sent, count: days }] : ["/api/desk/run", { ...sent, seed: Number(seed.value) }]));
      if (current !== request) return;
      if (sent.code !== undefined && written) keeper.saved = sent.code;
      data = reply;
      if (reply.history) history = reply.history;
      if (days > 1 && reply.real && !reply.new_kinds.length) { location.hash = "#/desk/results"; return; }
      notice.replaceChildren(...(reply.real ? [realDay(reply)] : again && Number(seed.value) === again.seed ? [lookingBack()] : []));
      const { problem } = reply;
      editor.markLine(problem?.part === mine.part ? problem.line : null);
      message.replaceChildren(...(kind !== "mine" ? [] : [
        !written ? el("p", { class: "quiet" }, mine.blank) : problem ? "" : el("p", { class: "good" }, "✓ Ran all day"),
        reply.printed ? el("details", {}, el("summary", {}, "Printed"), el("pre", {}, reply.printed)) : ""]));
      if (problem) (problem.part === mine.part ? message : notice).append(el("p", { class: "warn" }, explain(problem), days ? " No real day was used." : ""));
      tick = 0;
      draw();
      start();
    } catch (error) {
      if (current === request) notice.replaceChildren(el("p", { class: "warn" }, error.message));
    }
  }

  function realDay(reply) {
    kinds = reply.days;
    drawKinds();
    Object.assign(info, { days_traded: reply.real.at(-1).day, rounds_open: reply.rounds_open, deals_open: reply.deals_open });
    week.hidden = info.days_traded < 3;
    head.querySelector("nav").replaceWith(deskNav(info, job.name));
    return dayCard(reply);
  }

  const lookingBack = () => el("div", { class: "card real" }, el("div", { class: "row" }, tag(again.day ? `Day ${again.day} again` : "A day from a round"),
    el("span", { class: "quiet" }, `This is practice. ${again.day ? `On the day, the desk made ${cents(again.profit)}. ` : ""}What it makes now depends on the code and settings you have now.`)));

  function stop() {
    clearInterval(timer);
    timer = null;
    play.textContent = data && tick >= last() ? "Replay" : "Play";
  }

  function start() {
    if (!result()) return;
    if (tick >= last()) tick = 0;
    clearInterval(timer);
    const perSecond = Number(speed.value);
    const updates = Math.min(30, perSecond);
    let exact = tick;
    timer = setInterval(() => {
      exact += perSecond / updates;
      tick = Math.min(last(), Math.floor(exact));
      if (tick === last()) stop();
      draw();
    }, 1000 / updates);
    play.textContent = "Pause";
  }

  const draw = () => { if (data && page.contains(bar)) job.draw(data, result(), tick, { closed: tick >= last(), kind }); };

  window.addEventListener("resize", draw);
  await load();
  return () => { request += 1; stop(); window.removeEventListener("resize", draw); return keeper.stop(); };
}

// The pieces a day's profit is made of, as bars. `pieces` are [id, title, about].
export function profitPieces(pieces, split, profit) {
  const most = Math.max(1, ...pieces.map(([id]) => Math.abs(split[id])));
  return el("table", { class: "pieces" },
    el("tbody", {}, pieces.map(([id, title, about]) => el("tr", {}, el("th", { scope: "row" }, title, el("small", {}, about)),
      el("td", { class: "share" }, el("i", { class: split[id] < 0 ? "loss" : "", style: `width:${(100 * Math.abs(split[id])) / most}%` })), el("td", { class: "num" }, cents(split[id]))))),
    el("tfoot", {}, el("tr", {}, el("th", { scope: "row" }, "Profit"), el("td"), el("td", { class: "num" }, cents(profit)))));
}

export const panel = (title, ...children) => el("section", { class: "panel" }, title && el("h2", {}, title), ...children);
export const chartBox = () => el("div", { class: "desk-chart" });
