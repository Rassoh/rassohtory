// More side deals to play by hand. Each function gets one version and calls `done` with the answers.

import { el, plural, svg } from "./ui.js";

export const dollars = (value) => `${value < 0 ? "−" : ""}$${Math.abs(value).toLocaleString("en-AU", { minimumFractionDigits: value % 1 ? 2 : 0, maximumFractionDigits: 2 })}`;
const bold = (text) => el("b", {}, text);
const table = (...parts) => el("div", { class: "deal-table" }, parts);

export function parkCart({ sales }, done) {
  const answers = [];
  const days = sales[0].length;
  const most = Math.max(...sales.flat());
  let sold = 0;
  const text = el("p", { "aria-live": "polite" });
  const spots = sales.map((_, place) => {
    const [bars, about] = [el("div", { class: "spot-days" }), el("small")];
    const buttons = [1, 5].map((count) => el("button", { onclick: () => go(place, count), "aria-label": `Place ${place}, ${plural(count, "day")}` }, count === 1 ? "Go here" : "5 days"));
    return { bars, about, buttons, days: [], box: el("div", { class: "spot" }, el("b", {}, `Place ${place}`), bars, about, el("div", { class: "row" }, buttons)) };
  });
  function draw(last) {
    for (const { bars, about, buttons, days: seen } of spots) {
      bars.replaceChildren(...seen.map((amount) => el("i", { style: `height:${Math.max(2, (100 * amount) / most)}%`, title: dollars(amount) })));
      about.textContent = seen.length ? `${dollars(Math.round(seen.reduce((sum, amount) => sum + amount, 0) / seen.length))} a day, over ${plural(seen.length, "day")}` : "Not tried yet";
      for (const button of buttons) button.disabled = answers.length === days;
    }
    text.replaceChildren(last === undefined ? "" : `You sold ${dollars(last)} today. `, answers.length < days ? `Day ${answers.length + 1} of ${days}. ` : "That was the last day. ", "So far you've sold ", bold(dollars(sold)), ".");
  }
  function go(place, count) {
    let last;
    for (let day = 0; day < count && answers.length < days; day += 1) {
      last = sales[place][answers.length];
      answers.push(place);
      spots[place].days.push(last);
      sold += last;
    }
    draw(last);
    if (answers.length === days) done(answers);
  }
  draw();
  return table(el("div", { class: "spots" }, spots.map(({ box }) => box)), text, el("p", { class: "quiet" }, "Each bar is a day, and what the cart sold on it."));
}

export function dropPhones({ floors, phone, climb, pays, breaks }, done) {
  const answers = [];
  let [safe, broken, spent] = [0, floors, 0];
  const box = el("input", { type: "number", "aria-label": "Floor" });
  const slide = el("input", { type: "range", "aria-label": "Floor" });
  const go = el("button", { class: "primary", onclick: drop }, "Drop one from here");
  const text = el("p", { "aria-live": "polite" });
  const chart = el("div", { class: "desk-chart" });
  const log = el("ul", { class: "log" });
  const controls = el("div", { class: "row" }, el("label", { class: "field" }, "Floor ", box), go);
  slide.addEventListener("input", () => { slide.value = Math.min(broken - 1, Math.max(safe + 1, slide.value)); box.value = slide.value; draw(); });
  box.addEventListener("input", () => { slide.value = box.value; draw(); });
  function draw() {
    const [width, height, foot] = [860, 96, 58];
    const x = (floor) => 10 + (floor / floors) * (width - 20);
    const picture = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `Floors up to ${safe} are safe, and floor ${broken} breaks a phone` });
    picture.append(svg("rect", { class: "came", x: x(0), y: foot - 28, width: x(floors) - x(0), height: 28, rx: 4 }), svg("rect", { class: "safe", x: x(0), y: foot - 28, width: x(safe) - x(0), height: 28, rx: 4 }), svg("rect", { class: "broken", x: x(broken), y: foot - 28, width: x(floors) - x(broken), height: 28, rx: 4 }));
    for (const [floor, anchor] of [[0, "start"], [floors, "end"]]) picture.append(svg("text", { x: x(floor), y: height - 4, "text-anchor": anchor }, floor ? `Floor ${floor}` : "Street"));
    if (broken - safe > 1) picture.append(svg("line", { class: "at price", x1: x(Number(box.value)), x2: x(Number(box.value)), y1: 6, y2: foot + 6 }));
    chart.replaceChildren(picture);
  }
  function next() {
    // The slider stays as long as the building, so that it lines up with the picture.
    Object.assign(box, { min: safe + 1, max: broken - 1 });
    Object.assign(slide, { min: 0, max: floors });
    box.value = slide.value = Math.min(broken - 1, Math.max(safe + 1, box.value || Math.floor(floors / 2)));
    const over = broken - safe === 1;
    text.replaceChildren(over ? `Floor ${broken} is the lowest that breaks a phone. ` : `It survives floor ${safe} and breaks from floor ${broken}. `, "You've spent ", bold(dollars(spent)), over ? ` and keep ${dollars(pays - spent)}.` : ` of ${dollars(pays)}.`);
    controls.hidden = slide.hidden = over;
    draw();
    if (over) done(answers);
  }
  function drop() {
    const floor = Number(box.value);
    if (!Number.isInteger(floor) || floor <= safe || floor >= broken) { text.replaceChildren(`Choose a floor from ${safe + 1} to ${broken - 1}.`); return; }
    const gone = floor >= breaks;
    answers.push(floor);
    spent += climb + (gone ? phone : 0);
    if (gone) broken = floor; else safe = floor;
    log.prepend(el("li", {}, `Floor ${floor}: ${gone ? `broken, ${dollars(climb + phone)}` : `not a scratch, ${dollars(climb)}`}`));
    next();
  }
  next();
  return table(el("p", {}, "Each drop costs ", bold(dollars(climb)), " for the climb. A broken phone costs another ", bold(dollars(phone)), ". Nothing survives floor ", bold(String(floors)), "."), chart, slide, controls, text, log);
}

export function rentHall({ bookings, clean }, done) {
  const taken = new Set();
  const [opens, closes] = [8, 24];
  const at = (hour) => `${(100 * (hour - opens)) / (closes - opens)}%`;
  const clashes = (one, two) => bookings[one][0] < bookings[two][1] + clean && bookings[two][0] < bookings[one][1] + clean;
  const total = el("p", { "aria-live": "polite" });
  const bars = bookings.map(([start, end, pays], each) => el("button", { style: `left:${at(start)};width:${(100 * (end - start)) / (closes - opens)}%`, "aria-pressed": "false",
    "aria-label": `${start}:00 to ${end}:00 for ${dollars(pays)}`, title: `${start}:00 to ${end}:00`, onclick: () => { if (!taken.delete(each)) taken.add(each); draw(); } }, dollars(pays)));
  const go = el("button", { class: "primary", onclick: () => { draw(true); done([[...taken].sort((a, b) => a - b)]); } }, "Take these bookings");
  function draw(over = false) {
    bars.forEach((bar, each) => {
      bar.setAttribute("aria-pressed", String(taken.has(each)));
      bar.disabled = over || (!taken.has(each) && [...taken].some((other) => clashes(each, other)));
    });
    total.replaceChildren("Together, these pay ", bold(dollars([...taken].reduce((sum, each) => sum + bookings[each][2], 0))), ".");
    go.disabled = over;
  }
  draw();
  return table(el("p", {}, clean ? `The hall needs ${plural(clean, "hour")} of cleaning between two bookings.` : "One booking can start in the same hour that another one ends."),
    el("div", { class: "scroll" }, el("div", { class: "booked" }, el("div", { class: "clock" }, [8, 10, 12, 14, 16, 18, 20, 22, 24].map((hour) => el("small", { style: `left:${at(hour)}` }, `${hour}:00`))), bars.map((bar) => el("div", {}, bar)))),
    el("p", { class: "quiet" }, "Click a booking to take it. The ones that clash with it go dark. Click it again to give it back."), total, el("div", { class: "row" }, go));
}

export function queueRepairs({ jobs }, done) {
  const queue = [];
  const body = el("tbody");
  const text = el("p", { "aria-live": "polite" });
  const undo = el("button", { onclick: () => { queue.pop(); draw(); } }, "Undo");
  const go = el("button", { class: "primary", onclick: () => { draw(true); done([queue]); } }, "Start work");
  function draw(over = false) {
    let [clock, lost] = [0, 0];
    const ready = queue.map((each) => { clock += jobs[each][0]; lost += clock * jobs[each][1]; return clock; });
    body.replaceChildren(...jobs.map(([hours, loses], each) => {
      const place = queue.indexOf(each);
      return el("tr", { class: place < 0 ? "" : "live" }, el("td", {}, `Machine ${each}`), el("td", { class: "num" }, plural(hours, "hour")), el("td", { class: "num" }, `${dollars(loses)} an hour`),
        el("td", { class: "num" }, place < 0 ? "" : `after ${plural(ready[place], "hour")}, ${dollars(ready[place] * loses)} lost`),
        el("td", { class: "num" }, place < 0 ? el("button", { disabled: over, onclick: () => { queue.push(each); draw(); } }, queue.length ? "Do this next" : "Do this first") : `${place + 1}.`));
    }));
    text.replaceChildren(queue.length ? "So far, waiting costs the owners " : "Nobody is waiting for anything yet. Choose who goes first.", queue.length ? bold(dollars(lost)) : "", queue.length ? "." : "");
    undo.disabled = over || !queue.length;
    go.disabled = over || queue.length < jobs.length;
  }
  draw();
  return table(el("div", { class: "scroll" }, el("table", {}, el("thead", {}, el("tr", {}, ["Owner", "Repair takes", "Owner loses", "Done", ""].map((name, at) => el("th", { class: at ? "num" : "" }, name)))), body)), text, el("div", { class: "row" }, undo, go));
}

export function shareRounds({ rounds, drivers }, done) {
  const given = rounds.map(() => null);
  let picked = 0;
  const waiting = el("div", { class: "row" });
  const text = el("p", { "aria-live": "polite" });
  const go = el("button", { class: "primary", onclick: () => { draw(true); done([given]); } }, "Send them off");
  const names = "ABCD";
  const lines = Array.from({ length: drivers }, (_, driver) => {
    const [work, sum] = [el("div", { class: "work" }), el("span", { class: "num" })];
    const give = el("button", { onclick: () => { given[picked] = driver; picked = given.indexOf(null); draw(); } }, `Give to ${names[driver]}`);
    return { work, sum, give, row: [give, work, sum] };
  });
  const chip = (each, over) => el("button", { class: "chip", disabled: over, "aria-pressed": String(each === picked), onclick: () => { given[each] = null; picked = each; draw(); } }, `${rounds[each]} min`);
  function draw(over = false) {
    const busy = lines.map((_, driver) => rounds.reduce((sum, minutes, each) => sum + (given[each] === driver ? minutes : 0), 0));
    const last = Math.max(...busy);
    const longest = Math.max(last, rounds.reduce((sum, minutes) => sum + minutes, 0) / drivers);
    waiting.replaceChildren(...[...rounds.keys()].filter((each) => given[each] === null).map((each) => chip(each, over)));
    lines.forEach(({ work, sum, give }, driver) => {
      work.replaceChildren(...[...rounds.keys()].filter((each) => given[each] === driver).map((each) => { const part = chip(each, over); part.style.width = `${(100 * rounds[each]) / longest}%`; part.textContent = rounds[each]; return part; }));
      sum.textContent = `${busy[driver]} min`;
      give.disabled = over || picked < 0;
    });
    const left = given.filter((driver) => driver === null).length;
    text.replaceChildren(left ? `${plural(left, "round")} to go. ` : "", "The last driver is back after ", bold(`${last} minutes`), `, so the wages are ${dollars(last * drivers)}.`);
    go.disabled = over || left > 0;
  }
  draw();
  return table(el("p", { class: "quiet" }, "Pick a round and give it to a driver. Click a round again to take it back."), waiting, el("div", { class: "drivers" }, lines.flatMap(({ row }) => row)), text, el("div", { class: "row" }, go));
}

export function digCables({ places, rents, cables }, done) {
  const dug = new Set();
  const text = el("p", { "aria-live": "polite" });
  const go = el("button", { class: "primary", onclick: () => { draw(true); done([[...dug].sort((a, b) => a - b)]); } }, "Dig these");
  const map = el("div", { class: "map" });
  const x = (town) => places[town][0] * 8 + 30;
  const y = (town) => places[town][1] * 7 + 20;
  function draw(over = false) {
    const reached = new Set([0]);
    for (const _ of dug) for (const each of dug) { const [one, two] = cables[each]; if (reached.has(one) || reached.has(two)) reached.add(one).add(two); }
    const picture = svg("svg", { viewBox: "0 0 860 460", role: "group", "aria-label": "Map of the towns and the cables you could dig" });
    const lines = cables.map(([one, two, cost], each) => {
      const toggle = () => { if (over) return; if (!dug.delete(each)) dug.add(each); draw(); map.querySelector(`[data-each="${each}"]`)?.focus({ preventScroll: true }); };
      const line = svg("g", { class: `cable ${dug.has(each) ? "dug" : ""}`, role: "button", tabindex: over ? -1 : 0, "data-each": each, "aria-pressed": String(dug.has(each)), "aria-label": `Cable between town ${one} and town ${two}, ${dollars(cost)}` },
        svg("line", { class: "reach", x1: x(one), y1: y(one), x2: x(two), y2: y(two) }), svg("line", { x1: x(one), y1: y(one), x2: x(two), y2: y(two) }),
        svg("text", { x: (x(one) + x(two)) / 2, y: (y(one) + y(two)) / 2 + 4, "text-anchor": "middle" }, `$${cost}`));
      line.addEventListener("click", toggle);
      line.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); toggle(); } });
      return line;
    });
    picture.append(...lines, ...places.map((_, town) => svg("g", { class: `town ${reached.has(town) ? "on" : ""} ${town ? "" : "exchange"}` }, svg("circle", { cx: x(town), cy: y(town), r: 19 }),
      svg("text", { x: x(town), y: y(town) + 4, "text-anchor": "middle" }, town ? `$${rents[town]}` : "You"))));
    map.replaceChildren(picture);
    const rent = [...reached].reduce((sum, town) => sum + rents[town], 0);
    const cost = [...dug].reduce((sum, each) => sum + cables[each][2], 0);
    text.replaceChildren(`${reached.size > 1 ? plural(reached.size - 1, "town") : "No towns"} connected. Rent ${dollars(rent)}, less ${dollars(cost)} for digging, makes `, bold(dollars(rent - cost)), ".");
    go.disabled = over;
  }
  draw();
  return table(map, el("p", { class: "quiet" }, "Click a line to dig a cable there. The number on it is what that costs, and the number in a town is what it pays you."), text, el("div", { class: "row" }, go));
}

export function drawBag({ draws }, done) {
  const answers = [];
  let [won, stones] = [0, 0];
  const text = el("p", { "aria-live": "polite" });
  const inside = el("div", { class: "row coins" });
  const log = el("ul", { class: "log" });
  const more = el("button", { class: "primary", onclick: () => answer(true) }, "Draw one");
  const stop = el("button", { onclick: () => answer(false) }, "Stop here");
  const hold = () => dollars(won);
  function show(over) {
    const left = draws.slice(answers.filter(Boolean).length);
    inside.replaceChildren(...left.filter(Boolean).sort((a, b) => a - b).map((coin) => el("span", { class: "coin" }, `$${coin}`)), ...left.filter((thing) => !thing).map(() => el("span", { class: "coin stone" }, "Stone")));
    text.replaceChildren(over ? "It's over. You take home " : "You hold ", bold(hold()), ".");
    more.disabled = stop.disabled = over;
  }
  function answer(again) {
    if (again) {
      const thing = draws[answers.length];
      if (thing) won += thing; else { stones += 1; won = stones === 1 ? won / 2 : 0; }
      log.prepend(el("li", {}, thing ? `A ${dollars(thing)} coin. You hold ${hold()}.` : stones === 1 ? `A stone. It takes half, and you hold ${hold()}.` : "The second stone. It takes everything."));
    }
    answers.push(again);
    const over = !again || stones === 2 || !draws.slice(answers.length).some(Boolean);
    show(over);
    if (over) done(answers);
  }
  show(false);
  return table(el("p", { class: "quiet" }, "Still in the bag:"), inside, text, el("div", { class: "row" }, more, stop), log);
}

const FACTS = [["Size", "square metres"], ["Floor", "floors up"], ["Walk", "minutes to the station"]];

export function priceFlat({ sales, flat }, done) {
  const box = el("input", { type: "number", min: 0, value: Math.round(sales.reduce((sum, sale) => sum + sale[3], 0) / sales.length), "aria-label": "Your price, in thousands of dollars" });
  const across = el("select", { "aria-label": "Compare by" }, FACTS.map(([name, unit], at) => el("option", { value: at }, `${name}, in ${unit}`)));
  const chart = el("div", { class: "desk-chart" });
  function draw() {
    const [width, height, left, foot] = [860, 260, 56, 226];
    const by = Number(across.value);
    const [low, high] = [Math.min(flat[by], ...sales.map((sale) => sale[by])), Math.max(flat[by], ...sales.map((sale) => sale[by]))];
    const most = Math.ceil(Math.max(...sales.map((sale) => sale[3])) / 100) * 100;
    const x = (value) => left + 14 + ((value - low) / (high - low)) * (width - left - 28);
    const y = (value) => foot - (Math.min(most, value) / most) * (foot - 12);
    const picture = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `Prices of thirty flats by ${FACTS[by][0].toLowerCase()}, with your price` });
    for (let value = 0; value <= most; value += most > 600 ? 200 : 100) picture.append(svg("line", { class: "grid", x1: left, x2: width, y1: y(value), y2: y(value) }), svg("text", { x: left - 8, y: y(value) + 4, "text-anchor": "end" }, `$${value}k`));
    for (const value of [low, flat[by], high]) picture.append(svg("text", { x: x(value), y: height - 10, "text-anchor": "middle" }, String(value)));
    picture.append(svg("line", { class: "at resale", x1: x(flat[by]), x2: x(flat[by]), y1: 8, y2: foot }), svg("line", { class: "at price", x1: left, x2: width, y1: y(Number(box.value)), y2: y(Number(box.value)) }));
    for (const [size, floor, walk, price] of sales) picture.append(svg("circle", { class: "keeps", cx: x([size, floor, walk][by]), cy: y(price), r: 5 }, svg("title", {}, `${size} m², floor ${floor}, ${plural(walk, "minute")}: $${price}k`)));
    picture.append(svg("circle", { class: "sells", cx: x(flat[by]), cy: y(Number(box.value)), r: 6 }));
    chart.replaceChildren(picture);
  }
  box.addEventListener("input", draw);
  across.addEventListener("change", draw);
  const go = el("button", { class: "primary", onclick: () => { for (const item of [go, box]) item.disabled = true; done([Number(box.value)]); } }, "Say this price");
  draw();
  return table(el("p", {}, "For sale: ", bold(`${flat[0]} square metres`), ", floor ", bold(String(flat[1])), ", ", bold(plural(flat[2], "minute")), " from the station."),
    el("div", { class: "row" }, el("label", { class: "field" }, "Compare by ", across), el("label", { class: "field" }, "Your price, in thousands ", box), go), chart,
    el("details", {}, el("summary", {}, "All thirty sales as a table"), el("div", { class: "tape" }, el("table", {}, el("thead", {}, el("tr", {}, ["Size", "Floor", "Walk", "Price"].map((name) => el("th", { class: "num" }, name)))),
      el("tbody", {}, [...sales].sort((a, b) => a[0] - b[0]).map(([size, floor, walk, price]) => el("tr", {}, [`${size} m²`, floor, `${walk} min`, `$${price}k`].map((value) => el("td", { class: "num" }, String(value))))))))));
}
