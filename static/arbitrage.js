"use strict";

// The server works out every result before the replay starts. This file only
// decides how much of the recorded run to show, so playback can't change it.

const $ = (id) => document.getElementById(id);
const BASELINE = "0";

const state = {
  run: null,        // the last /api/run response
  cursor: 0,        // newest row on screen; also the simulated time in ms
  timer: null,
  selected: null,   // order index within the run
  request: 0,       // lets a newer request win over a slower, older one
};

// ---------- helpers ----------

function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  fill(node, attributes, children);
  return node;
}

function svg(tag, attributes = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  fill(node, attributes, children);
  return node;
}

function fill(node, attributes, children) {
  for (const [name, value] of Object.entries(attributes)) {
    if (value !== null && value !== undefined) node.setAttribute(name, value);
  }
  node.append(...children);   // strings become text, never HTML
}

const cents = (value) => `${value}¢`;
const signed = (value) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value)}¢`;
const percent = (rate) => rate === null ? "N/A" : `${Math.round(rate * 1000) / 10}%`;

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("The Aegis server isn't answering. Check that python -m aegis is still running.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `The server returned an error (${response.status}).`);
  return data;
}

function notice(text) {
  $("notice").textContent = text || "";
  $("notice").hidden = !text;
}

// ---------- the recorded run ----------

const lastRow = () => state.run.quotes.length - 1;
const atEnd = () => state.cursor >= lastRow();
const chosen = () => state.run.runs[$("delay").value];
const baseline = () => state.run.runs[BASELINE];
const comparing = () => $("delay").value !== BASELINE;

// An order that would arrive after the tape expires when the tape ends.
const isSettled = (order) =>
  order.status === "expired" ? atEnd() : order.arrival_time <= state.cursor;

// ---------- drawing ----------

function render() {
  if (!state.run) return;
  $("fact-seed").textContent = state.run.scenario === "session" ? state.run.seed : "Fixed tape";
  $("fact-time").textContent = `${state.cursor} ms of ${lastRow()} ms`;
  $("fact-mode").textContent = state.run.mode === "bot" ? "My Bot" : "Demo, scripted";
  $("play").textContent = state.timer ? "Pause" : atEnd() ? "Replay" : "Play";
  $("step").disabled = $("end").disabled = atEnd();
  renderPrices();
  renderChart();
  renderLog();
  renderInspector();
  renderComparison();
}

function renderPrices() {
  const [aBid, aAsk, bBid, bAsk] = state.run.quotes[state.cursor];
  const prices = { "a-bid": aBid, "a-ask": aAsk, "b-bid": bBid, "b-ask": bAsk };
  const order = chosen().orders.find((item) => item.signal_time === state.cursor);
  const linked = order
    ? [`${order.buy_venue.toLowerCase()}-ask`, `${order.sell_venue.toLowerCase()}-bid`] : [];
  for (const [id, price] of Object.entries(prices)) {
    $(id).querySelector("b").textContent = cents(price);
    $(id).classList.toggle("live", linked.includes(id));
  }
  $("wire").classList.toggle("live", Boolean(order));
  $("wire-text").textContent = order
    ? `Signal: buy ${order.buy_venue}, sell ${order.sell_venue}` : "No signal on this row";
  if (order) {
    // The bid sits level with the top of the drawing and the ask with the bottom.
    const height = { ask: 93, bid: 27 };
    const buyOnA = order.buy_venue === "A";
    $("wire-line").setAttribute("y1", buyOnA ? height.ask : height.bid);
    $("wire-line").setAttribute("y2", buyOnA ? height.bid : height.ask);
  }
}

const plot = { left: 52, right: 14, top: 12, bottom: 26, height: 180 };

function ticks(low, high) {
  const rough = (high - low) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const size = Math.max(1, [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough));
  const values = [];
  for (let v = Math.ceil(low / size) * size; v <= high; v += size) values.push(v);
  return values;
}

function chartScale() {
  const width = $("chart").clientWidth;
  // Use the whole run for the scale so the axis stays still during the replay.
  const values = [0, ...chosen().equity, ...baseline().equity];
  let low = Math.min(...values);
  let high = Math.max(...values);
  if (high === low) high = low + 4;
  const padding = (high - low) * 0.08;
  low = low < 0 ? low - padding : low;
  high += padding;
  const innerWidth = width - plot.left - plot.right;
  const innerHeight = plot.height - plot.top - plot.bottom;
  return {
    width, low, high,
    x: (time) => plot.left + (time / Math.max(1, lastRow())) * innerWidth,
    y: (value) => plot.top + (1 - (value - low) / (high - low)) * innerHeight,
    time: (x) => Math.round(((x - plot.left) / innerWidth) * lastRow()),
  };
}

function stepPath(equity, scale) {
  let path = `M${scale.x(0)},${scale.y(equity[0])}`;
  for (let t = 1; t <= state.cursor; t += 1) {
    path += `H${scale.x(t)}`;
    if (equity[t] !== equity[t - 1]) path += `V${scale.y(equity[t])}`;
  }
  return path;
}

function renderChart() {
  const scale = chartScale();
  const chart = $("chart-svg");
  const bottom = plot.height - plot.bottom;
  const right = scale.width - plot.right;
  chart.setAttribute("viewBox", `0 0 ${scale.width} ${plot.height}`);
  chart.replaceChildren();

  for (const value of ticks(scale.low, scale.high)) {
    const y = scale.y(value);
    chart.append(
      svg("line", { class: value === 0 ? "zero" : "grid", x1: plot.left, x2: right, y1: y, y2: y }),
      svg("text", { x: plot.left - 8, y: y + 4, "text-anchor": "end" }, value === 0 ? "0¢" : signed(value)),
    );
  }
  const step = Math.max(1, Math.ceil(lastRow() / 6 / 10) * (lastRow() > 10 ? 10 : 1));
  for (let t = 0; t <= lastRow(); t += step) {
    chart.append(svg("text", { x: scale.x(t), y: plot.height - 8, "text-anchor": "middle" }, `${t} ms`));
  }
  const cursorX = scale.x(state.cursor);
  chart.append(svg("line", { class: "cursor", x1: cursorX, x2: cursorX, y1: plot.top, y2: bottom }));
  chart.append(svg("path", { class: "run", d: stepPath(chosen().equity, scale) }));
  if (comparing()) {
    chart.append(svg("path", { class: "run base", d: stepPath(baseline().equity, scale) }));
  }
  chart.append(svg("line", { id: "hover-line", class: "hover-line", y1: plot.top, y2: bottom, visibility: "hidden" }));

  const legend = [el("span", {}, el("i"), `${$("delay").value} ms delay`)];
  if (comparing()) legend.push(el("span", {}, el("i", { class: "base" }), "0 ms delay"));
  $("legend").replaceChildren(...legend);
}

function showTooltip(event) {
  if (!state.run) return;
  const scale = chartScale();
  const pointer = event.clientX - $("chart").getBoundingClientRect().left;
  const time = Math.min(state.cursor, Math.max(0, scale.time(pointer)));
  const lines = [`t = ${time} ms`, `${$("delay").value} ms delay  ${signed(chosen().equity[time])}`];
  if (comparing()) lines.push(`0 ms delay  ${signed(baseline().equity[time])}`);
  const tooltip = $("tooltip");
  tooltip.textContent = lines.join("\n");
  tooltip.hidden = false;
  const x = scale.x(time);
  const flip = x + tooltip.offsetWidth + 12 > scale.width;
  tooltip.style.left = `${flip ? x - tooltip.offsetWidth - 10 : x + 10}px`;
  const line = $("hover-line");
  line.setAttribute("x1", x);
  line.setAttribute("x2", x);
  line.setAttribute("visibility", "visible");
}

function hideTooltip() {
  $("tooltip").hidden = true;
  $("hover-line")?.setAttribute("visibility", "hidden");
}

const OUTCOMES = {
  filled: ["✓ Filled", "good"],
  cancelled: ["✕ Cancelled", "warn"],
  expired: ["◷ Expired", "warn"],
};

function outcome(order) {
  const [text, style] = isSettled(order) ? OUTCOMES[order.status] : ["… In flight", ""];
  return el("span", { class: style }, text);
}

function renderLog() {
  const missedOnly = $("missed-only").checked;
  const rows = [];
  chosen().orders.forEach((order, index) => {
    if (order.signal_time > state.cursor) return;
    if (missedOnly && !(isSettled(order) && order.status !== "filled")) return;
    const name = `Buy ${order.buy_venue}, sell ${order.sell_venue}`;
    const row = el("tr", { "data-index": index, class: index === state.selected ? "selected" : null },
      el("td", {}, `${order.signal_time} ms`),
      el("td", {}, `${order.arrival_time} ms`),
      el("td", {}, el("button", { "aria-pressed": index === state.selected }, name)),
      el("td", {}, outcome(order)),
      el("td", { class: "num" }, isSettled(order) && order.status === "filled" ? signed(order.pnl) : "–"));
    rows.unshift(row);   // newest first
  });
  // Rebuilding the rows drops keyboard focus, so put it back.
  const focused = document.activeElement?.closest?.("#log tr")?.dataset.index;
  $("log").replaceChildren(...rows);
  if (focused !== undefined) $("log").querySelector(`tr[data-index="${focused}"] button`)?.focus();
  const empty = $("log-empty");
  empty.hidden = rows.length > 0;
  if (missedOnly) empty.textContent = "None of your signals has failed to fill so far.";
  else if (state.run.mode === "demo" && state.run.scenario === "session") {
    empty.textContent = "Prices only. The scripted demo has no orders for this market. Run my bot sends yours.";
  } else empty.textContent = "No signals so far.";
}

function legRow(label, limit, arrival, passed, wording) {
  return el("tr", {},
    el("th", { scope: "row" }, label),
    el("td", { class: "num" }, cents(limit)),
    el("td", { class: "num" }, arrival === null ? "–" : cents(arrival)),
    el("td", { class: passed === null ? "" : passed ? "good" : "warn" },
      passed === null ? "No quote" : passed ? "✓ Within limit" : `✕ ${wording}`));
}

function renderInspector() {
  const order = state.selected === null ? null : chosen().orders[state.selected];
  if (!order || order.signal_time > state.cursor) {
    $("inspector").replaceChildren(
      el("p", { class: "empty" }, "Select an order in the event log to compare its limits with the prices on arrival."));
    return;
  }
  const settled = isSettled(order);
  const parts = [
    el("p", {}, `Order seen at ${order.signal_time} ms, arriving at ${order.arrival_time} ms: `, outcome(order)),
  ];
  if (settled) {
    const expired = order.status === "expired";
    parts.push(
      el("table", {},
        el("thead", {}, el("tr", {},
          el("th", {}, "Leg"), el("th", { class: "num" }, "Limit"),
          el("th", { class: "num" }, "Arrival"), el("th", {}, "Result"))),
        el("tbody", {},
          legRow(`Buy ${order.buy_venue} ask`, order.buy_limit, expired ? null : order.arrival_ask,
            expired ? null : order.buy_ok, "Above limit"),
          legRow(`Sell ${order.sell_venue} bid`, order.sell_limit, expired ? null : order.arrival_bid,
            expired ? null : order.sell_ok, "Below limit"))),
      el("p", {}, order.reason));
    if (order.status === "filled") {
      parts.push(el("p", {}, `Sold ${cents(order.sell_price)} − bought ${cents(order.buy_price)} − fees ${cents(order.fees)} = `,
        el("b", {}, signed(order.pnl))));
    }
  } else {
    parts.push(el("p", {}, `Limits: buy at ${cents(order.buy_limit)} or less, sell at ${cents(order.sell_limit)} or more.`));
  }
  if (state.run.mode === "bot") {
    parts.push(el("p", { class: "footnote" },
      `Your code reported an edge of ${signed(order.reported_edge)}. Profit is worked out from the fill prices, not from that number.`));
  }
  $("inspector").replaceChildren(...parts);
}

function renderComparison() {
  if (!atEnd()) {
    $("comparison").replaceChildren(el("p", { class: "empty" }, "Totals appear when the replay reaches the last row."));
    return;
  }
  const delay = $("delay").value;
  const columns = comparing() ? [baseline().summary, chosen().summary] : [baseline().summary];
  const row = (label, read) => el("tr", {},
    el("th", { scope: "row" }, label),
    ...columns.map((summary) => el("td", { class: "num" }, read(summary))));
  const table = el("table", {},
    el("thead", {}, el("tr", {}, el("th", {}, "Same prices and signals"), el("th", { class: "num" }, "0 ms"),
      ...(comparing() ? [el("th", { class: "num" }, `${delay} ms`)] : []))),
    el("tbody", {},
      row("Signals", (s) => s.signals),
      row("Filled pairs", (s) => s.filled),
      row("Cancelled pairs", (s) => s.cancelled),
      row("Expired pairs", (s) => s.expired),
      row("Fill rate", (s) => percent(s.fill_rate)),
      row("Fees", (s) => cents(s.fees)),
      row("Net profit", (s) => signed(s.net_pnl))));
  const parts = [table];
  if (!comparing()) parts.push(el("p", { class: "footnote" }, "Choose a longer order delay to compare it with 0 ms."));
  $("comparison").replaceChildren(...parts);
}

// ---------- replay ----------

function pause() {
  clearInterval(state.timer);
  state.timer = null;
}

function moveTo(row) {
  state.cursor = Math.min(row, lastRow());
  if (atEnd()) pause();
  render();
}

function play() {
  if (atEnd()) restart();
  const rowsPerSecond = Number($("speed").value);
  // Above 20 rows a second, move several rows per screen update.
  const updates = Math.min(rowsPerSecond, 20);
  state.timer = setInterval(() => moveTo(state.cursor + rowsPerSecond / updates), 1000 / updates);
  render();
}

function restart() {
  pause();
  state.cursor = 0;
  state.selected = null;
}

// ---------- loading runs ----------

async function load(mode, { autoplay = false } = {}) {
  const request = ++state.request;
  const scenario = $("scenario").value;
  $("run-bot").disabled = $("run-demo").disabled = true;
  if (mode === "bot") $("run-bot").textContent = "Running…";
  try {
    const data = await api("/api/run", { mode, scenario });
    if (request !== state.request) return;
    if (!data.ok) {
      const place = data.error.file
        ? `\n${data.error.file}${data.error.line ? `, line ${data.error.line}` : ""}` : "";
      const printed = data.error.printed ? `\n\nPrinted by your code:\n${data.error.printed}` : "";
      notice(`${data.error.title}\n${data.error.message}${place}${printed}\n\nYour bot sent no orders. What's on screen is the previous run.`);
      return;
    }
    notice("");
    state.run = data;
    $("speed").value = scenario === "session" ? "20" : "1";
    setProgress(data.progress);
    restart();
    if (autoplay) play(); else render();
  } catch (error) {
    if (request === state.request) notice(error.message);
  } finally {
    if (request === state.request) {
      // The market menu must match what is on screen.
      if (state.run) $("scenario").value = state.run.scenario;
      $("run-bot").disabled = $("run-demo").disabled = false;
      $("run-bot").textContent = "Run my bot";
    }
  }
}

// ---------- mission panel ----------

function setProgress(progress) {
  const { completed, status, passed, total } = progress;
  const edited = progress.changed_since_pass;
  // A finished mission stays finished, but later edits can still break the checks.
  const [text, style] = edited ? ["Edited since it passed", "warn"]
    : status === "passed" ? ["Checks passed", "good"]
    : completed ? ["Completed, checks now failing", "warn"]
    : status === "failed" ? [`${passed} of ${total} checks pass`, "warn"]
    : ["Pending", ""];
  $("mission-status").textContent = text;
  $("mission-status").className = `badge ${style}`;
  let next;
  if (!progress.file_exists) next = "player/mission_01.py is missing. Ask Claude to put the blank exercise back.";
  else if (edited) next = "Run the checks again on your latest version.";
  else if (status === "passed") next = "Pick the seeded session, run your bot, then inspect a missed trade.";
  else if (status === "failed") next = "Run the checks and read the first failure.";
  else next = "Open the file in VS Code, write the function, save it, then run the checks.";
  $("next-action").textContent = next;
}

async function runChecks() {
  const button = $("run-checks");
  button.disabled = true;
  button.textContent = "Running checks…";
  try {
    const data = await api("/api/check", {});
    $("check-details").hidden = false;
    $("check-details").open = true;
    $("check-output").textContent = data.output;
    setProgress(data.progress);
  } catch (error) {
    notice(error.message);
  } finally {
    button.disabled = false;
    button.textContent = "Run checks";
  }
}

// ---------- events ----------

$("play").addEventListener("click", () => {
  if (!state.run) return;
  if (state.timer) { pause(); render(); } else play();
});
$("step").addEventListener("click", () => { if (state.run) { pause(); moveTo(state.cursor + 1); } });
$("end").addEventListener("click", () => { if (state.run) { pause(); moveTo(lastRow()); } });
$("reset").addEventListener("click", () => { if (state.run) { restart(); render(); } });
$("speed").addEventListener("change", () => { if (state.timer) { pause(); play(); } });
$("delay").addEventListener("change", () => {
  // Every delay was worked out from the same signals, so nothing runs again.
  if (state.run) { restart(); render(); }
  api("/api/delay", { delay: Number($("delay").value) }).catch((error) => notice(error.message));
});
$("scenario").addEventListener("change", () => load(state.run ? state.run.mode : "demo"));
$("run-demo").addEventListener("click", () => { $("scenario").value = "tutorial"; load("demo", { autoplay: true }); });
$("run-bot").addEventListener("click", () => load("bot", { autoplay: true }));
$("run-checks").addEventListener("click", runChecks);
$("missed-only").addEventListener("change", () => { if (state.run) renderLog(); });
$("log").addEventListener("click", (event) => {
  const row = event.target.closest("tr");
  if (!row) return;
  state.selected = Number(row.dataset.index);
  renderLog();
  renderInspector();
});
$("chart").addEventListener("pointermove", showTooltip);
$("chart").addEventListener("pointerleave", hideTooltip);
window.addEventListener("resize", () => { if (state.run) renderChart(); });

(async function start() {
  try {
    const progress = await api("/api/progress");
    $("delay").value = String(progress.last_delay);
    setProgress(progress);
  } catch (error) {
    notice(error.message);
  }
  load("demo");
})();
