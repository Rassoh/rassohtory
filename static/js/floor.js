// The Trade page: the player's code trading a made-up market, one millisecond at a time.

import { api, el, cents, icon, plural, shortcut, tag, toast } from "./ui.js";
import { deskNav } from "./desk.js";
import { dayCard, everyWindow, moreInputs, skillOrLuck } from "./bench.js";
import { introCard } from "./intros.js";
import { plot } from "./chart.js";
import { tripsPanel } from "./trips.js";
import { BROKEN, explain } from "./problems.js";
import { autosave, makeEditor, swapIn, tabbed, unsaved, versionList } from "./editor.js";
import { loadExample, tourSeen, walkthrough } from "./tutorial.js";

const SPEEDS = { "20 ms a second": 20, "60 ms a second": 60, "200 ms a second": 200 };
// `wanted` is what the link asked for: a part to show off, or a market from the past to look at again.
export async function tradingFloor(page, head, info, [wanted, ...detail]) {
  const { game, strategy, margin, limit, orders, inputs } = info;
  const tools = game.tools;
  const installed = tools.filter((tool) => tool.installed);
  let tool = (installed.find((item) => item.id === wanted) || installed[0])?.id || null;
  let kind = "house";
  let data = null;
  let tick = 0;
  let timer = null;
  let request = 0;
  let history = strategy.history;
  let tour = null;   // set while the walkthrough has the desk
  let kinds = info.days;                                             // kinds of day met so far, which practice can use
  const again = await pastMarket(wanted, detail);

  const part = (id) => game.parts.find((item) => item.id === id && item.installed);
  const busy = () => !tour && info.products.find((item) => item.id === product.value).busy;
  const toolInfo = () => (tour ? { ...tools[0], fast: false } : tools.find((item) => item.id === tool));
  const result = () => data?.results[data.delay]?.[kind];
  const last = () => data.market.mids.length - 1;

  // ----- controls -----

  const number = (attributes) => el("input", { type: "number", ...attributes });
  const size = number({ min: 2, max: 100, value: again?.size ?? 20 });
  const seed = number({ min: 0, max: 2147483647, value: again?.seed ?? 42 });
  const day = el("select");
  const drawKinds = () => day.replaceChildren(...kinds.map((item) => el("option", { value: item.id, selected: item.id === (day.value || again?.kind) }, item.title)));
  drawKinds();
  const stopAt = number({ min: 1, max: 100000, value: info.loss_limit });
  const guarded = el("input", { type: "checkbox", checked: true });
  const product = el("select", {}, info.products.map((item) => el("option", { value: item.id, disabled: !item.owned,
    selected: again ? item.id === again.product : item.owned && item.busy && ["filter", "limiter"].includes(wanted) }, item.owned ? item.id : `${item.id} (needs ${item.need})`)));
  const fees = el("input", { type: "checkbox", checked: true });
  const picker = el("select", { disabled: !installed.length }, installed.length
    ? installed.map((item) => el("option", { value: item.id, selected: item.id === tool }, item.title)) : el("option", {}, "None built yet"));
  const speed = el("select", {}, Object.entries(SPEEDS).map(([name, value]) => el("option", { value, selected: value === 60 }, name)));
  const play = el("button", { class: "primary", onclick: () => (timer ? stop() : start()) }, "Play");
  const skip = el("button", { onclick: () => { if (data) { tick = last(); stop(); draw(); } } }, "Skip to close");
  const canTrade = () => installed.length > 0 || kind === "mine";
  const real = el("button", { class: "go", onclick: () => load(1), title: "A market nobody has seen, traded once and put on your record" }, "Trade a real day");
  const week = el("button", { onclick: () => load(5) }, "Trade 5");
  product.addEventListener("change", () => load());
  day.addEventListener("change", () => load());
  stopAt.addEventListener("change", () => load());
  guarded.addEventListener("change", () => load());
  picker.addEventListener("change", () => { tool = picker.value; load(); });
  for (const box of [size, seed, fees]) box.addEventListener("change", () => load());
  speed.addEventListener("change", () => { if (timer) start(); });
  const dayBox = el("label", {}, "Kind of day ", day);
  const bar = el("section", { class: "card desk-bar" }, play, skip,
    el("label", {}, "Stock ", product), el("label", {}, "Line ", picker), el("label", {}, "Window ", size),
    el("label", {}, "Market ", seed), el("button", { onclick: () => { seed.value = Number(seed.value) + 1; load(); } }, "Next market"), dayBox,
    part("fees") && el("label", {}, fees, " Charge fees"),
    part("risk") && el("label", {}, guarded, " Stop after losing ", stopAt, "¢"),
    el("label", {}, "Playback ", speed), el("span", { class: "row push" }, real, week));
  const drawBar = () => {
    dayBox.hidden = kinds.length < 2;
    real.hidden = !canTrade();
    windows.panel.hidden = !info.windows_open || !tool;
    trips.panel.hidden = !info.days_traded;
    week.hidden = !canTrade() || info.days_traded < 3;
  };

  // ----- the five stages, which update as the market plays -----

  const stage = (name, symbol) => {
    const value = el("strong", {});
    const about = el("p", {});
    const foot = el("div", { class: "foot" });
    const box = el("section", { class: "stage" }, el("header", {}, icon(symbol), name), value, about, foot);
    return { box, value, about, foot };
  };
  const feed = stage("1. Prices arrive", "feed");
  const line = stage("2. Your line", "line");
  const brain = stage("3. Strategy decides", "brain");
  const gateway = stage("4. Order travels", "clock");
  const bank = stage("5. Trade and profit", "bank");
  bank.about.textContent = "Shares held now, and what you'd have if you closed out.";

  function drawStages() {
    const item = toolInfo();
    const first = tools[0];
    const myFilter = busy() && part("filter");
    feed.about.textContent = myFilter ? "Two feeds send every price, in case one is late. Your filter drops the second copy."
      : "The best price to sell at (bid) and to buy at (ask), in cents.";
    feed.foot.replaceChildren(myFilter ? el("a", { href: `#/unit/${myFilter.unit}/${myFilter.step}` }, "Your code: ", myFilter.problem) : "");
    line.box.classList.toggle("empty", !item);
    line.about.textContent = item ? "What your code says the stock is worth. It gets each new price through next()." : "Empty. An average you write goes here and says what the stock is worth.";
    line.foot.replaceChildren(item ? el("a", { href: `#/unit/${item.unit}/${item.step}` }, `Your code: ${item.problem}`)
      : first ? el("a", { href: `#/unit/${first.unit}` }, `Build it in Training: ${first.problem}`) : "");
    brain.about.textContent = kind === "house" ? `The house rule compares the price with your line. It holds at most 1 share.` : `Your decide() picks how many shares to hold, up to ${limit} either way.`;
    const rack = !tour && game.upgrades.find((upgrade) => upgrade.id === "rack")?.status === "owned";
    const fast = Boolean(item?.fast);
    const linked = !tour && game.owned.includes("link");
    const trip = linked ? 0 : rack ? 1 : 2;
    gateway.value.textContent = `${trip + (fast ? 0 : 3)} ms`;
    gateway.about.textContent = `${linked ? "Under 1 ms" : `${trip} ms`} to reach the exchange${fast ? ". Your fast code adds nothing" : ", plus 3 ms until your line passes its speed trial"}. The price can move in that time.${
      !busy() ? "" : part("limiter") ? ` Your limiter keeps to ${orders.most} orders in any ${orders.window} ms.` : ` CQX limits orders, so the desk waits ${orders.gap} ms after each one.`}`;
    gateway.foot.replaceChildren(!fast && item ? el("a", { href: `#/unit/${item.unit}/${item.step}` }, "Speed up your code")
      : !rack ? el("a", { href: "#/desk/upgrades" }, "See the server rack") : "");
  }

  // ----- left: who decides -----

  const house = el("div", { class: "tab-body" },
    el("p", {}, "The desk's own simple rule, so you can see your line trade straight away:"),
    el("ul", {},
      el("li", {}, `Buy 1 share when the ask is at least ${margin}¢ below your line.`),
      el("li", {}, `Sell 1 share when the bid is at least ${margin}¢ above your line.`),
      el("li", {}, "Get out when the price is back at your line.")),
    el("p", { class: "quiet" }, "Selling a share you don't own is called going short. You buy it back later, and profit if the price has fallen."),
    !installed.length && el("div", { class: "card" }, el("h3", {}, "It can't trade yet"),
      el("p", {}, "Without your line it has nothing to compare prices with. You can watch the market now, or write a strategy that uses only the bid and ask.")));

  const status = el("span", { class: "quiet" }, "Saved");
  const holder = el("div", { class: "editor" });
  const message = el("div", { class: "results", "aria-live": "polite", style: "flex:0 1 auto;max-height:40%" });
  const run = el("button", { class: "go", onclick: () => load() }, "Run on this market");
  const mine = el("div", { class: "strategy" },
    el("div", { class: "toolbar" }, el("code", {}, "decide"), status),
    holder, el("div", { class: "toolbar" }, el("span", { class: "quiet" }, `${shortcut("Return")} runs it`), run), moreInputs(inputs, ABOUT_INPUTS, "decide"), message);
  const versions = el("div", { class: "tab-body" });

  const editor = makeEditor(holder, unsaved("desk") ?? strategy.code, { run: () => load(), submit: () => load(), leaveTo: () => run, name: "Strategy editor" });
  const keeper = autosave(editor, { key: "desk", path: "/api/desk/draft", saved: strategy.saved, starter: strategy.starter, status });
  const describe = (entry) => (entry.event === "replaced" ? "Kept before a change" : entry.event === "round" ? `${entry.round}: place ${entry.place} of ${entry.of}` : entry.status === "ok"
    ? `Market ${entry.market}: ${cents(entry.profit)}` : (BROKEN[entry.status] || entry.status));
  const drawVersions = () => versions.replaceChildren(...versionList(history, describe, async (version) => {
    try {
      await swapIn(editor, keeper, version, `/api/desk/version/${version}`);
      history = (await api("/api/desk")).strategy.history;
      tabs.show("My strategy");
    } catch (error) { toast(error.message); }
  }));
  let ready = false;   // the tabs open once before the page is on screen
  const choose = (next) => { if (kind !== next) { kind = next; stop(); data = null; load(); } };
  const tabs = tabbed([
    { name: "House rule", symbol: "bank", panel: house, onshow: () => ready && choose("house") },
    { name: "My strategy", symbol: "brain", panel: mine, onshow: () => { editor.refresh(); if (ready) choose("mine"); } },
    { name: "Versions", symbol: "versions", panel: versions, onshow: drawVersions },
  ]);

  // ----- right and below: charts and results -----

  const notice = el("div", { class: "notice", "aria-live": "polite" });
  const key = el("span", {});
  const chart = el("div", { class: "desk-chart" });
  const moneyChart = el("div", { class: "desk-chart" });
  const tape = el("div", { class: "tape" });
  const summary = el("div");
  const luck = skillOrLuck({ info, kind: () => kind, called: () => "House rule", starter: strategy.starter, editor, keeper, setup: () => setup() });

  const windows = everyWindow({ kind: () => kind, days: () => kinds, starter: strategy.starter, editor, keeper, setup: () => setup(), use: (count) => { size.value = count; load(); window.scrollTo({ top: 0, behavior: "smooth" }); } });

  let looked = null;       // the trip that's marked on the chart
  const trips = tripsPanel((trip) => { stop(); looked = [trip.from, trip.to]; draw(); chartPanel.scrollIntoView({ behavior: "smooth", block: "center" }); });
  const ladder = info.game.owned.includes("book") ? el("section", { class: "panel book-panel" }) : null;
  const flow = el("div", { class: "flow" }, feed.box, line.box, brain.box, gateway.box, bank.box);
  const legs = el("section", { class: "panel", hidden: true });      // the two stocks behind a pair
  const broker = el("select", { onchange: () => draw() }, el("option", { value: "" }, "Nobody"), (info.brokers || []).map((name) => el("option", { value: name }, name)));
  const others = el("div", { class: "tape short" });
  const othersPanel = game.owned.includes("names") && el("section", { class: "panel" }, el("div", { class: "row spread" }, el("h2", {}, "Other people's trades"),
    el("label", { class: "field" }, "Show on the chart ", broker)), others);
  const chartPanel = el("section", { class: "panel" }, el("div", { class: "legend" }, el("span", {}, el("i", { class: "key" }), "Mid price"), key, el("span", {}, "▲ bought"), el("span", {}, "▼ sold")), chart);
  const moneyPanel = el("section", { class: "panel" }, el("h2", {}, "Profit so far"), moneyChart);
  const main = el("div", { class: "desk-main" }, el("section", { class: "pane" }, tabs.bar, house, mine, versions),
    el("div", { class: "desk-side" }, chartPanel, legs, othersPanel, ladder ? el("div", { class: "money-row" }, moneyPanel, ladder) : moneyPanel));
  const help = el("button", { onclick: startTour }, icon("hint"), "How this works");
  head.lastElementChild.prepend(help);

  const newcomer = el("div", { class: "newcomer" });      // where something new gets introduced
  const introduce = () => { if (!newcomer.childElementCount) newcomer.replaceChildren(introCard(info) || ""); };
  introduce();
  page.replaceChildren(head, newcomer, flow, bar, notice, main,
    el("div", { class: "desk-lower" },
      el("section", { class: "panel" }, el("h2", {}, "Trades"), tape),
      el("section", { class: "panel" }, el("h2", {}, "What a faster desk would be worth"), summary)),
    trips.panel, luck.panel, windows.panel,
    el("p", { class: "quiet" }, `Prices are made up${part("fees") ? "" : ", there are no fees"} and your orders never move the market, so results say nothing about real profits.`));
  tabs.show("House rule");
  ready = true;
  editor.refresh();
  drawStages();

  // ----- running and playing -----

  const setup = () => ({ product: product.value, size: Number(size.value), tool, strategy: kind, fees: fees.checked, day: day.value,
    ...(part("risk") && guarded.checked ? { stop: Number(stopAt.value) } : {}),
    ...(kind === "mine" ? { code: editor.getValue(), based_on: keeper.saved } : {}) });

  // Plays the practice market in the controls, or with `days`, the next real ones.
  async function load(days = 0) {
    const current = ++request;
    stop();
    drawBar();
    const written = editor.getValue() !== strategy.starter;
    if (kind === "mine") await keeper.save();
    luck.clear();
    windows.clear();
    drawStages();
    // An untouched starter has nothing to run, so just show the market.
    const sent = setup();
    if (kind === "mine" && !written) sent.strategy = "house";
    try {
      if (days && kind === "mine" && !written) throw new Error("Write your strategy first, or use the house rule.");
      const reply = await api(...(days ? ["/api/desk/day", { ...sent, count: days }] : ["/api/desk/run", { ...sent, seed: Number(seed.value) }]));
      if (current !== request) return;
      if (sent.code !== undefined && written) keeper.saved = sent.code;
      data = reply;
      history = reply.history;
      notice.replaceChildren(...(reply.real ? realDay(reply) : again && sent.seed === undefined && Number(seed.value) === again.seed ? [lookingBack()] : []));
      if (days > 1 && reply.real && !reply.new_kinds.length) { location.hash = "#/desk/results"; return; }
      const { problem } = reply;
      editor.markLine(problem?.part === "strategy" ? problem.line : null);
      message.replaceChildren(...(kind !== "mine" ? [] : [
        !written ? el("p", { class: "quiet" }, "Write decide, then run it. It can use the bid, the ask, your line if you've built one, and what you hold.")
          : problem ? "" : el("p", { class: "good" }, "✓ Ran on every price"),
        reply.printed ? el("details", {}, el("summary", {}, "Printed"), el("pre", {}, reply.printed)) : ""]));
      if (problem) {
        const text = el("p", { class: "warn" }, explain(problem), days ? " No real day was used." : "");
        (problem.part === "strategy" ? message : notice).append(text);
      }
      tick = 0;
      looked = null;
      draw();
      start();
    } catch (error) {
      if (current === request) notice.replaceChildren(el("p", { class: "warn" }, error.message));
    }
  }

  function realDay(reply) {
    const { day: number } = reply.real.at(-1);
    kinds = reply.days;
    drawKinds();
    Object.assign(info, { days_traded: number, rounds_open: reply.rounds_open, deals_open: reply.deals_open, windows_open: reply.windows_open });
    drawBar();
    head.querySelector("nav").replaceWith(deskNav(info, "trade"));
    introduce();
    return [dayCard(reply)];
  }

  const lookingBack = () => el("div", { class: "card real" }, el("div", { class: "row" }, tag(again.day ? `Day ${again.day} again` : "A day from a round"),
    el("span", { class: "quiet" }, `This is practice.${again.day ? ` On the day, the desk made ${cents(again.profit)}.` : ""} What it makes now depends on the code and settings you have now.`)));

  function stop() {
    clearInterval(timer);
    timer = null;
    play.textContent = data && tick >= last() ? "Replay" : "Play";
  }

  function start() {
    if (!data) return;
    if (tick >= last()) tick = 0;
    looked = null;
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

  // ----- the walkthrough borrows the boxes and charts, and plays its own small market -----

  async function startTour() {
    const current = ++request;
    stop();
    let example;
    try { example = await loadExample(); } catch (error) { toast(error.message); return load(); }
    if (current !== request) return null;
    const before = kind;
    const first = tools[0];
    kind = "house";
    data = example;
    tour = { line: false };
    page.classList.add("touring");
    flow.inert = true;
    const { card, begin } = walkthrough({
      example, facts: { margin, built: installed.length > 0, problem: first?.problem || "Moving average" },
      buildLink: first && `#/unit/${first.unit}`,
      parts: { feed: feed.box, line: line.box, brain: brain.box, gateway: gateway.box, bank: bank.box, chart: chartPanel, money: moneyPanel },
      show: (to, { line: lineShown, from }) => {
        clearInterval(timer);
        timer = null;
        tour.line = lineShown;
        tick = from ?? to;
        if (to <= tick || matchMedia("(prefers-reduced-motion: reduce)").matches) tick = to;
        else timer = setInterval(() => { tick += 1; if (tick >= to) { clearInterval(timer); timer = null; } draw(); }, 110);
        draw();
      },
      finish: () => {
        card.remove();
        page.classList.remove("touring");
        page.querySelectorAll(".lit").forEach((part) => part.classList.remove("lit"));
        flow.inert = false;
        tour = null;
        kind = before;
        data = null;
        help.focus({ preventScroll: true });
        load();
      },
    });
    main.prepend(card);
    drawStages();
    tick = 0;
    begin();
    return null;
  }

  const shares = (count) => (count === 0 ? "Hold none" : count > 0 ? `Own ${count}` : `Short ${-count}`);

  function draw() {
    if (!data) return;
    const { market } = data;
    const now = result();
    const trades = now ? now.trades.filter((trade) => trade.tick <= tick) : [];
    const shown = data.screen ? data.screen[tick] : tick;     // which price has reached the desk
    feed.value.textContent = `${market.bids[shown]} / ${market.asks[shown]}`;
    feed.box.classList.toggle("sending", shown < tick);
    line.value.textContent = data.line ? data.line[tick].toFixed(1) : "No line";
    brain.value.textContent = now ? shares(now.targets[tick]) : "Waiting";
    bank.value.textContent = now ? `${shares(now.positions[tick])}, ${cents(now.equity[tick])}` : "No trades";
    const moving = Boolean(now?.in_flight[tick]);
    gateway.box.classList.toggle("sending", moving);
    const charged = Boolean(data.parts?.includes("fees"));
    const paid = trades.reduce((sum, trade) => sum + trade.fee, 0);
    bank.foot.replaceChildren(now ? el("span", { class: "quiet" }, plural(trades.length, "trade"), charged && `, ${paid}¢ in fees`) : "");
    brain.foot.replaceChildren(el("span", { class: "quiet" }, moving ? "Order on its way" : ""));

    const lineShown = data.line && (!tour || tour.line);
    key.replaceChildren(...(lineShown ? [el("i", { class: `key ${data.tool}` }), tour ? "What a share is worth" : `Your ${toolInfo().title.toLowerCase()}`] : []));
    const lines = [["price", market.mids]];
    if (lineShown) lines.push([data.tool, data.line]);
    const marks = (market.news || []).filter(([at]) => at <= tick).map(([at, way]) => ({ at, text: way === "up" ? "News ▲" : "News ▼" }));
    chart.replaceChildren(plot({ width: chart.clientWidth, height: 280, tick, lines, trades: [...theirs(broker.value), ...trades], marks, band: looked, unit: (value) => `${value}¢`, name: "Price, with your line and trades" }));
    if (othersPanel) drawOthers(others, theirs());
    legs.hidden = !market.legs;
    if (market.legs) drawLegs(legs, market.legs, tick);
    if (ladder && market.book) drawBook(ladder, { market, shown, levels: info.levels, gauge: data.gauge?.[tick] });
    moneyChart.replaceChildren(now ? plot({ width: moneyChart.clientWidth, height: 150, tick, lines: [["profit", now.equity]], trades: [], zero: true, unit: cents, name: "Profit so far in cents" })
      : el("p", { class: "quiet" }, "Shown once something trades."));
    tape.replaceChildren(trades.length ? el("table", {},
      el("thead", {}, el("tr", {}, ["Time", "Trade", "Saw", "Got", ...(charged ? ["Fee"] : []), "Why"].map((name) => el("th", {}, name)))),
      el("tbody", {}, [...trades].reverse().map((trade) => el("tr", {},
        el("td", {}, `${trade.tick} ms`), el("td", {}, `${trade.side === "buy" ? "▲ Buy" : "▼ Sell"} ${trade.shares}`),
        el("td", {}, `${trade.seen}¢`), el("td", {}, `${trade.price}¢`), charged && el("td", {}, `${trade.fee}¢`), el("td", { class: "why" }, trade.reason)))))
      : el("p", { class: "quiet" }, now ? "No trades yet." : "Every trade is listed here with the reason for it."));
    drawSummary(now);
    trips.draw(now, tick >= last());
  }

  // What other people have traded so far, through one broker or all of them.
  const theirs = (only) => (tour || only === "" ? [] : (data.market.tape || []).slice(0, tick + 1).flatMap((ticks, at) => ticks.filter(([name]) => !only || name === only)
    .map(([name, side, count, price]) => ({ tick: at, side, shares: count, price, name, tone: "other", reason: `Through ${name}.` }))));

  function drawSummary(now) {
    if (!now || tick < last()) {
      summary.replaceChildren(el("p", { class: "quiet" }, now ? "Shown when the market closes." : "Shown once something trades."));
      return;
    }
    const describe = ({ fast_code: fast, rack, link }) => [fast && "Fast code", link ? "microwave link" : rack && "server rack"].filter(Boolean).join(" and ") || "Neither";
    const named = (option) => { const text = describe(option); return text[0].toUpperCase() + text.slice(1); };
    const charged = data.parts?.includes("fees");
    const late = data.screen?.filter((shown, at) => shown < at).length;
    summary.replaceChildren(el("table", {},
      el("thead", {}, el("tr", {}, el("th", {}, "Same trades wanted, with"), el("th", { class: "num" }, "Delay"), el("th", { class: "num" }, "Lost to delay"), charged && el("th", { class: "num" }, "Fees"), el("th", { class: "num" }, "Profit"))),
      el("tbody", {}, data.setups.map((option) => {
        const run = data.results[option.delay][kind];
        const live = option.delay === data.delay;
        return el("tr", { class: live ? "live" : "" }, el("th", { scope: "row" }, named(option), live && " (you)"),
          el("td", { class: "num" }, `${option.delay} ms`), el("td", { class: "num" }, cents(-run.slippage)), charged && el("td", { class: "num" }, cents(-run.fees)), el("td", { class: "num" }, cents(run.profit)));
      }))),
    el("p", { class: "quiet", style: "margin-top:10px" }, "Lost to delay is how much worse your prices were than the ones on screen when you decided. A slower desk sometimes gets lucky."),
    ...(!data.screen ? [] : [el("p", { class: "quiet", style: "margin-top:10px" }, `The price on screen was out of date for ${late} of ${last() + 1} ms. With one feed it would have been ${data.one_feed_late} ms. `
      + (now.held_back ? `The order limit held your orders back for ${now.held_back} ms in total.` : "The order limit never held you back."))]));
  }

  window.addEventListener("resize", draw);
  await (tourSeen() || again ? load() : startTour());
  return () => { request += 1; stop(); window.removeEventListener("resize", draw); return keeper.stop(); };
}

// A real day by its number, or a day from a round by its stock, kind and market.
async function pastMarket(wanted, [first, kind, seed]) {
  if (wanted === "look") return { product: first, kind, seed: Number(seed) };
  if (wanted !== "day") return null;
  return (await api("/api/desk/results")).days.find((item) => item.day === Number(first)) || null;
}

const ABOUT_INPUTS = {
  time: "how many ms the market has been open, from 0 to 399",
  limit: "the most shares you may hold today, either way",
  memory: "a dictionary that's empty every morning. Whatever you put in it is still there at the next price",
  book: "the shares waiting at the three best prices: `book[\"bids\"]` and `book[\"asks\"]` are lists of `(price, shares)`, best price first",
  news: "`\"up\"` or `\"down\"` for 30 ms after a headline, otherwise `None`",
  trades: "the trades other people have made since the last price, as a list of `(broker, \"buy\" or \"sell\", shares, price)`. It's often empty",
  pulled: "the price your pulled price code works out from the best prices and the shares waiting there",
  stretch: "how unusual the price is, from your Stretch class. It looks back over as many prices as the window says",
};

// The two stocks behind a pair, on one chart.
function drawLegs(box, { names, prices }, tick) {
  const chart = el("div", { class: "desk-chart" });
  box.replaceChildren(el("h2", {}, "The two stocks behind it"),
    el("div", { class: "legend" }, el("span", {}, el("i", { class: "key" }), names[0]), el("span", {}, el("i", { class: "key held" }), names[1]), el("span", {}, `${names[0]} minus ${names[1]} is the price above`)), chart);
  chart.append(plot({ width: chart.clientWidth, height: 130, tick, lines: [["price", prices[0]], ["held", prices[1]]], unit: (value) => `${value}¢`, name: `Prices of ${names.join(" and ")}` }));
}

// The latest trades by other people, newest first.
function drawOthers(box, trades) {
  box.replaceChildren(trades.length ? el("table", {}, el("thead", {}, el("tr", {}, ["Time", "Broker", "Trade", "Price"].map((name) => el("th", {}, name)))),
    el("tbody", {}, trades.slice(-60).reverse().map((trade) => el("tr", {}, el("td", {}, `${trade.tick} ms`), el("td", {}, trade.name),
      el("td", {}, `${trade.side === "buy" ? "▲ Buy" : "▼ Sell"} ${trade.shares}`), el("td", {}, `${trade.price}¢`)))))
    : el("p", { class: "quiet" }, "Nobody has traded yet."));
}

// The shares waiting at each price, sellers above and buyers below.
function drawBook(box, { market, shown, levels, gauge }) {
  const [bids, asks] = market.book[shown];
  const most = 26;
  const row = (side, price, shares) => el("tr", { class: side }, el("td", {}, `${price}¢`), el("td", {}, el("i", { style: `width:${Math.min(100, (100 * shares) / most)}%` })), el("td", { class: "num" }, shares));
  box.replaceChildren(el("h2", {}, "Order book"),
    el("table", { "aria-label": "Shares waiting at each price" }, el("tbody", {},
      ...levels.map((away, at) => row("ask", market.asks[shown] + away, asks[at])).reverse(),
      ...levels.map((away, at) => row("bid", market.bids[shown] - away, bids[at])))),
    gauge === undefined || gauge === null ? "" : el("div", { class: "gauge", role: "img", "aria-label": `Your book gauge says ${gauge.toFixed(2)}` },
      el("span", {}, "Sellers"), el("div", {}, el("i", { style: `left:${50 + 50 * Math.max(-1, Math.min(1, gauge))}%` })), el("span", {}, "Buyers")));
}
