// Side deals: small puzzles about money. Each is answered by hand first, then by code.

import { api, el, icon, plural, shortcut, svg, toast } from "./ui.js";
import { refreshStanding } from "./main.js";
import { deskHead } from "./desk.js";
import { approachList } from "./code.js";
import { BROKEN } from "./problems.js";
import { autosave, makeEditor, swapIn, tabbed, unsaved, versionList } from "./editor.js";
import { digCables, dollars, drawBag, dropPhones, parkCart, priceFlat, queueRepairs, rentHall, shareRounds } from "./tables.js";

const whole = (value) => dollars(Math.round(value));
const afterBets = (doublings) => dollars(Math.round(10000 * 2 ** doublings) / 100);

// What each deal says, how one is played by hand, and how its result reads.
const DEALS = {
  pitches: {
    story: ["You have one lemonade cart, sixty days of summer, and five places where you could park it. Some places are better than others, and they stay that way all summer. But every single day has luck in it too, so one bad day proves nothing.",
      "Each morning you choose a place. You only see what you sold there, never what you'd have sold somewhere else."],
    play: parkCart, show: whole,
    verdict: (yours, theirs) => `Luck aside, the places you chose sell ${whole(yours)} in sixty days. The reference answer's sell ${whole(theirs)}.`,
  },
  drops: {
    story: ["A phone maker wants to know how far its new phone can fall. You drop it from a building, one floor after another or in any order you like, until you know the lowest floor that breaks it. Every floor is equally likely to be the one.",
      "A phone that survives can be used again. A broken one has to be paid for. They give you a fixed amount for the answer, and you keep what you don't spend."],
    play: dropPhones, show: dollars,
    verdict: (yours, theirs) => `You ${yours < 0 ? "lose" : "keep"} ${dollars(Math.abs(yours))}. In the same building, the reference answer ${theirs < 0 ? "loses" : "keeps"} ${dollars(Math.abs(theirs))}. One building is partly luck, so code gets 200 of them.`,
  },
  hall: {
    story: ["You rent out a hall by the hour, from 8:00 to 24:00. About a dozen people want it for tomorrow, and each has told you when they need it and what they'd pay.",
      "The hall only holds one party at a time. Choose the ones that pay you most together."],
    play: rentHall, show: dollars,
    verdict: (yours, theirs) => (yours === theirs ? `Your bookings pay ${dollars(yours)}, and nothing pays more.` : `Your bookings pay ${dollars(yours)}. The reference answer's pay ${dollars(theirs)}.`),
  },
  repairs: {
    story: ["Every machine in your workshop belongs to somebody who can't work without it. You know how long each repair takes, and what each owner loses in every hour until theirs is done. You can only repair one at a time.",
      "Put them in the order that costs all the owners together as little as possible. Compared with working in the order they came, how much can you save?"],
    play: queueRepairs, show: (value) => dollars(Math.round(-value)), said: (yours, theirs) => `On average, waiting costs the owners ${yours} with your code, and ${theirs} with the reference answer.`,
    verdict: (yours, theirs) => (yours === theirs ? `Waiting costs the owners ${dollars(-yours)}, and no order costs less.` : `Waiting costs the owners ${dollars(-yours)}. With the reference answer's order it's ${dollars(-theirs)}.`),
  },
  rounds: {
    story: ["Your bakery has a list of delivery rounds for the morning, and a few drivers. They leave together, and nobody goes home before the last one is back. Until then, every driver gets a dollar a minute.",
      "Share out the rounds so that the last driver is back as early as possible."],
    play: shareRounds, show: (value) => dollars(Math.round(-value)), said: (yours, theirs) => `On average, the wages are ${yours} with your code, and ${theirs} with the reference answer.`,
    verdict: (yours, theirs) => (yours === theirs ? `The wages are ${dollars(-yours)}, and nobody could make them less.` : `The wages are ${dollars(-yours)}. The reference answer gets everybody home for ${dollars(-theirs)}.`),
  },
  cables: {
    story: ["You run a small telephone exchange, and eight towns would like to be connected. Each pays you rent if some way of cables leads from it to the exchange, through other towns if need be.",
      "Digging is expensive, and nobody says you have to reach them all. Choose the cables that leave you with the most."],
    play: digCables, show: dollars,
    verdict: (yours, theirs) => (yours === theirs ? `Your cables make ${dollars(yours)}, and nothing makes more.` : `Your cables make ${dollars(yours)}. The reference answer's make ${dollars(theirs)}.`),
  },
  bag: {
    story: ["There's a bag of coins in front of you, with two stones in it. Draw as often as you like, without looking. Every coin is yours. The first stone takes half of what you hold. The second takes all of it, and ends the game.",
      "You can see what's still in the bag, and you can stop at any time and keep what you hold."],
    play: drawBag, show: dollars,
    verdict: (yours, theirs) => `You take home ${dollars(yours)}. With the same draws, the reference answer takes home ${dollars(theirs)}. One bag is mostly luck. With code, you play 200 of them.`,
  },
  flats: {
    story: ["A friend is about to sell a flat, and offers you $100 for telling them what it's worth. Every thousand dollars you're out by takes a dollar off that, so a bad guess can even cost you up to $100.",
      "You have thirty flats that were sold nearby, with their size, their floor and the walk to the station. Prices always differ a little for no good reason. And now and then somebody sells to a cousin for half of what a flat is worth."],
    play: priceFlat, show: dollars,
    verdict: (yours, theirs) => `Your price ${yours < 0 ? "costs" : "earns"} you ${dollars(Math.abs(yours))}. The reference answer's earns ${dollars(theirs)}.`,
  },
  cafe: {
    story: ["A café owner has to decide tonight how much milk to buy. She'll pay you $60 for a guess at how many people will come tomorrow, and takes off $3 for every person you're out by.",
      "You can see how many came on each of the last forty days. Some of that is luck. Some of it isn't, because now and then an office opens around the corner, or moves away."],
    play: guessTomorrow, show: dollars,
    verdict: (yours, theirs) => `Tomorrow is partly luck too. Over every way it could go, your guess earns ${dollars(yours)} on average. The reference answer's earns ${dollars(theirs)}.`,
  },
  hands: {
    story: ["Rock beats scissors, scissors beat paper and paper beats rock. You play thirty rounds for a dollar each against somebody who thinks they're impossible to read.",
      "Most people have habits. Some have a favourite, some go round in circles, and some always do the same thing after a rock. A few have no habit at all, and against them nobody can do better than luck."],
    play: playHands, show: dollars,
    verdict: (yours, theirs) => `You ${yours < 0 ? "lost" : "made"} ${dollars(Math.abs(yours))}. The reference answer ${theirs < 0 ? "lost" : "made"} ${dollars(Math.abs(theirs))} against the same thirty moves.`,
  },
  price: {
    story: ["Every spring, sixty farmers sell you one crate of apples each. Every farmer has a lowest price in mind and keeps it secret. You name one price for all of them. Whoever's secret is at or below it sells to you, and everybody gets the price you named.",
      "Last year's secrets are below, one dot for each farmer. This year's will be much like them, but not the same."],
    play: namePrice, show: whole,
    verdict: (yours, theirs) => `In an average year, your price makes ${whole(yours)}. The reference answer's makes ${whole(theirs)}.`,
  },
  changers: {
    story: ["You have $1,000 and a street full of money changers. Each one swaps one kind of money for another, and their rates don't quite agree. Walk from one to the next and come home with more dollars than you took.",
      "You only have time for a few swaps, and most walks lose money. If nothing pays, staying at home is an answer too."],
    play: walkRound, show: dollars,
    verdict: (yours, theirs) => `Your walk makes ${dollars(yours)}. The reference answer's makes ${dollars(theirs)}.`,
  },
  cards: {
    story: ["There are ten cards, numbered 1 to 10. Five of them lie face down on the table. A trader wants to bet on their total, and you make the prices: a bid you'd pay for it, and an ask you'd sell it for, at most 4 apart.",
      "She has no idea what the cards are. She guesses a total. If her guess is above your ask, she buys from you, and if it's below your bid, she sells to you. Then one card is turned over and you give new prices. After four rounds, every trade is settled at the real total."],
    play: makeMarket, show: dollars,
    verdict: (yours, theirs) => `You made ${dollars(yours)}. The reference answer made ${dollars(theirs)} from the same cards and guesses. One game is mostly luck. With code, you play 200 of them.`,
  },
  offers: {
    story: ["You're selling one old van. Buyers come one at a time, and each makes one offer. Say yes and the van is sold. Say no and that buyer is gone for good.",
      "You know the least and the most that anybody ever offers, and that every amount in between is equally likely. If you turn everybody away, the last buyer gets it, whatever they offer."],
    play: sellVan, show: whole,
    verdict: (yours, theirs) => `You sold for ${whole(yours)}. The reference answer sold for ${whole(theirs)} to the same buyers.`,
  },
  stakes: {
    story: ["You start with $100, and a dealer offers you twelve bets, one after another. For each, she tells you your chance of winning and what every dollar pays if you win. She's honest. You decide how much of your money to put on it.",
      "Some of her bets are good and some are bad. Even a good one can go wrong, and whatever you lose isn't there for the next bet."],
    play: placeBets, show: afterBets,
    verdict: (yours, theirs) => `Your own twelve bets were partly luck. So we played your stakes 101 times: the middle result is ${afterBets(yours)}. The reference answer's is ${afterBets(theirs)}.`,
  },
  loaves: {
    story: ["You run a bakery. Every evening you decide how many loaves to bake for the morning, and by then it's too late to change your mind. Every loaf costs you money. If you run out, people go home without one, and if you bake too many, a pig farmer takes the rest for very little.",
      "Below is how many loaves people wanted on each day of the last eight weeks. Tomorrow will be much like the same day in other weeks, but nobody can say exactly."],
    play: bakeLoaves, show: dollars,
    verdict: (yours, theirs) => `On an average day like tomorrow, your loaves make ${dollars(yours)}. The reference answer's make ${dollars(theirs)}.`,
  },
  battery: {
    story: ["You have a big battery and the price of power for every hour of tomorrow. Buy power when it's cheap, keep it, and sell it when it's dear. When there's more sun and wind than anybody can use, the price can even drop below zero, and then you're paid to take it.",
      "The battery starts empty. It only holds so much, only so much fits through the cable in an hour, and every unit you sell wears it out a little. Whatever is left at midnight is worth nothing."],
    play: runBattery, show: dollars,
    verdict: (yours, theirs) => `Your day makes ${dollars(yours)}. The reference answer's makes ${dollars(theirs)}${yours === theirs ? ", so there's nothing left to find" : ""}.`,
  },
  bids: {
    story: ["A jar of coins is for sale, and nobody has counted it. You and a few others each take a quick look and guess what's in it. Then everybody writes down one bid in secret. The highest bid wins the jar and pays that amount.",
      "The others are predictable. Each takes a fixed amount off their own guess and bids what's left, and you know how much each of them takes off. You don't know their guesses."],
    play: writeBid, show: dollars,
    verdict: (yours, theirs) => `One jar is partly luck. Over every jar that your guess could have meant, your bid makes ${dollars(yours)} on average. The reference answer's makes ${dollars(theirs)}.`,
  },
  teams: {
    story: ["Five teams trade for your firm, and you decide how much of its money each one gets. Below is what every team made on each of the last sixty days, added up, for every $1,000 it had.",
      "All five are about equally good, and sixty days are too few to tell who's better. But some have a much bumpier ride than others, and some may be making the same bet without knowing it. Your backers want steady results. They score you by your average day, divided by how much your days differ."],
    play: shareMoney, show: (value) => value.toFixed(2),
    verdict: (yours, theirs) => `Over a year, your split scores ${yours.toFixed(2)}. The reference answer's scores ${theirs.toFixed(2)}. Any one team alone scores 1.00.`,
  },
};

const CLOSED_SHOWN = 3;

export async function showDeals(page, [wanted, number]) {
  const info = await api("/api/desk/deals");
  refreshStanding(info.game);
  const chosen = info.deals.find((deal) => deal.id === wanted) || info.deals.find((deal) => deal.open && (deal.best || 0) < deal.scores[1]) || info.deals.find((deal) => deal.open) || info.deals[0];
  const list = el("nav", { class: "card flush round-list", "aria-label": "Side deals" });
  // The first few that are still closed are enough to look forward to.
  const closed = info.deals.filter((deal) => !deal.open && deal !== chosen);
  const listed = [...info.deals.filter((deal) => !closed.includes(deal)), ...closed.slice(0, CLOSED_SHOWN)];
  const drawList = () => list.replaceChildren(el("ol", {}, listed.map((deal) => el("li", {},
    el("a", { href: `#/desk/deals/${deal.id}`, "aria-current": deal === chosen ? "page" : null }, icon(!deal.open ? "lock" : deal.best >= deal.scores[1] ? "check" : "coin"),
      el("span", {}, deal.title, el("small", {}, !deal.open ? "Not open yet" : deal.best !== null ? `Your code: ${deal.best}%` : deal.hand ? "Tried by hand" : "Open")))))), closed.length > CLOSED_SHOWN ? el("p", { class: "quiet more" }, `${closed.length - CLOSED_SHOWN} more open as you finish topics.`) : "");
  drawList();
  const detail = el("div", { class: "round-detail" });
  const fresh = !info.seen.includes("deals-how");
  const how = el("details", { class: "card how", open: fresh }, el("summary", {}, "How side deals work"),
    el("ol", {}, ["These have nothing to do with the stocks on your desk. They're the kind of puzzle traders like, and get asked in interviews.",
      "Play a few by hand first. Every go is a new version, with other numbers.",
      `Then write a function that answers any version. It gets all ${info.versions} of them, and its total is compared with a reference answer's, which counts as 100%.`,
      "Doing well pays credits. Doing nearly as well as the reference answer pays more, and shows you how it works."].map((step) => el("li", {}, step))),
    el("div", { class: "row" }, el("button", { onclick: () => { how.open = false; } }, "Got it")));
  if (fresh) how.addEventListener("toggle", () => { if (!how.open) api("/api/desk/seen", { name: "deals-how" }).catch(() => {}); });
  page.replaceChildren(deskHead(info, "deals"), how, el("div", { class: "rounds" }, list, detail));
  const { story } = DEALS[chosen.id];
  detail.append(el("section", { class: "card contest" }, el("h2", {}, chosen.title), story.map((text) => el("p", {}, text)),
    !chosen.open && el("p", { class: "warn" }, "This one opens when you finish ", el("a", { href: `#/unit/${chosen.unit}` }, `“${chosen.topic}”`), " in Training.")));
  if (!chosen.open) return null;
  return playDeal(detail, chosen, await api(`/api/desk/deal/${chosen.id}`), number, info.versions, drawList);
}

function playDeal(detail, deal, mine, first, versions, drawList) {
  const { play, show, verdict, said = (yours, theirs) => `On average, your code makes ${yours} and the reference answer makes ${theirs}.` } = DEALS[deal.id];
  const base = `/api/desk/deal/${deal.id}`;

  // ----- by hand -----

  const hand = el("div", { class: "tab-body deal" });
  async function deals(number) {
    const at = Number.isInteger(number) && number >= 0 && number < versions ? number : Math.floor(Math.random() * versions);
    const version = await api(`${base}/${at}`);
    const after = el("div", { class: "verdict", "aria-live": "polite" });
    const table = play(version, async (answers) => {
      try {
        const { yours, reference } = await api(`${base}/hand`, { number: at, answers });
        deal.hand += 1;
        drawList();
        after.replaceChildren(el("p", {}, verdict(yours, reference)), el("div", { class: "row" },
          el("button", { class: "primary", onclick: () => deals() }, "Another version"), el("button", { onclick: () => deals(at) }, "Same one again"),
          el("button", { onclick: () => tabs.show("With code") }, "Write code for it")));
      } catch (error) { toast(error.message); deals(at); }
    });
    hand.replaceChildren(el("p", { class: "quiet" }, `Version ${at}`), table, after);
  }

  // ----- with code -----

  const status = el("span", { class: "quiet" }, "Saved");
  const holder = el("div", { class: "editor" });
  const out = el("div", { class: "results", "aria-live": "polite" });
  const run = el("button", { class: "go", onclick: () => test() }, `Answer all ${versions} versions`);
  const entry = mine.starter.match(/def (\w+)/)[1];
  const code = el("div", { class: "deal-code" }, el("div", { class: "toolbar" }, el("code", {}, entry), status), holder,
    el("div", { class: "toolbar" }, el("span", { class: "quiet" }, `${shortcut("Return")} runs it`), run), out);
  const past = el("div", { class: "tab-body" });
  const worked = el("div", { class: "tab-body" });
  const editor = makeEditor(holder, unsaved(`deal-${deal.id}`) ?? mine.code, { run: () => test(), submit: () => test(), leaveTo: () => run, name: `${deal.title} editor` });
  const keeper = autosave(editor, { key: `deal-${deal.id}`, path: `${base}/draft`, saved: mine.saved, starter: mine.starter, status });

  const levels = () => el("ul", { class: "levels" }, deal.scores.map((needed, at) => el("li", { class: (mine.best || 0) >= needed ? "done" : "" },
    icon((mine.best || 0) >= needed ? "check" : "coin"), `${needed}%`, el("span", { class: "quiet" }, `${plural(deal.credits[at], "credit")}${at ? ", and you see how the reference does it" : ""}`))));
  out.replaceChildren(levels());

  async function test() {
    if (run.disabled) return;
    if (editor.getValue() === mine.starter) { out.replaceChildren(el("p", { class: "quiet" }, `Write ${entry} first. The text at the top says what it's given and what to give back.`), levels()); return; }
    run.disabled = true;
    out.replaceChildren(el("p", { class: "quiet" }, "Answering…"));
    try {
      await keeper.save();
      const sent = editor.getValue();
      const reply = await api(`${base}/test`, { code: sent, based_on: keeper.saved });
      keeper.saved = sent;
      mine.history = reply.history;
      const { problem } = reply;
      editor.markLine(problem?.line ?? null);
      const printed = reply.printed ? el("details", {}, el("summary", {}, "Printed"), el("pre", {}, reply.printed)) : "";
      if (problem) {
        out.replaceChildren(el("p", { class: "warn" }, `${BROKEN[problem.status] || "Your code stopped"}${problem.where ? ` ${problem.where}` : ""}${problem.message ? `: ${problem.message}` : "."}${problem.line ? ` Line ${problem.line}.` : ""}`), printed);
        return;
      }
      const better = reply.score > (mine.best ?? -1);
      const opened = reply.score >= deal.scores[1] && !mine.approaches;
      if (better) mine.best = deal.best = reply.score;
      drawList();
      if (opened) mine.approaches = (await api(base)).approaches;
      if (reply.credits) refreshStanding();
      out.replaceChildren(
        el("div", { class: "score" }, el("b", {}, `${reply.score}%`), el("div", { class: "scale", role: "img", "aria-label": `${reply.score}% of the reference answer` },
          el("i", { style: `width:${Math.min(100, reply.score)}%` }), deal.scores.map((needed) => el("span", { style: `left:${needed}%`, title: `${needed}%` })))),
        el("p", {}, said(show(reply.average), show(reply.reference))),
        reply.credits ? el("p", { class: "good" }, `✓ +${reply.credits} credits`) : "",
        levels(),
        opened && mine.approaches ? el("p", {}, "The reference answer is open now, in the last tab.") : "",
        reply.behind.length ? el("div", {}, el("h3", {}, "Where it fell furthest behind"), el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Version"), el("th", { class: "num" }, "Yours"), el("th", { class: "num" }, "Reference"), el("th", {}, ""))),
          el("tbody", {}, reply.behind.map((row) => el("tr", {}, el("td", {}, String(row.number)), el("td", { class: "num" }, show(row.yours)), el("td", { class: "num" }, show(row.reference)),
            el("td", { class: "num" }, el("button", { class: "quiet-button", onclick: () => { deals(row.number); tabs.show("By hand"); } }, "Play it by hand"))))))) : "",
        printed);
    } catch (error) {
      out.replaceChildren(el("p", { class: "warn" }, error.message));
    } finally { run.disabled = false; }
  }

  const describe = (item) => (item.event === "replaced" ? "Kept before a change" : item.status === "ok" ? `${item.score}% of the reference` : BROKEN[item.status] || item.status);
  const drawPast = () => past.replaceChildren(...versionList(mine.history, describe, async (version) => {
    try {
      await swapIn(editor, keeper, version, `${base}/version/${version}`);
      mine.history = (await api(base)).history;
      tabs.show("With code");
    } catch (error) { toast(error.message); }
  }));
  const drawWorked = () => worked.replaceChildren(...(mine.approaches ? approachList(mine.approaches)
    : [el("p", { class: "quiet" }, icon("lock"), ` This opens when your code reaches ${deal.scores[1]}%.`)]));
  const tabs = tabbed([
    { name: "By hand", symbol: "task", panel: hand },
    { name: "With code", symbol: "brain", panel: code, onshow: () => editor.refresh() },
    { name: "Versions", symbol: "versions", panel: past, onshow: drawPast },
    { name: "How the reference does it", symbol: "book", panel: worked, onshow: drawWorked },
  ]);
  detail.append(el("section", { class: "pane deal-pane" }, tabs.bar, hand, code, past, worked));
  deals(first === undefined ? undefined : Number(first)).catch((error) => toast(error.message));
  if (mine.saved !== null && mine.saved !== mine.starter && first === undefined) tabs.show("With code");
  return () => keeper.stop();
}

// ---------- the deals by hand ----------

function namePrice({ past, resale }, done) {
  const low = Math.min(...past) - 5;
  const high = Math.max(...past, resale) + 5;
  const box = el("input", { type: "number", min: 0, max: 1000, value: Math.round((low + high) / 2), "aria-label": "Your price" });
  const slide = el("input", { type: "range", min: low, max: high, value: box.value, "aria-label": "Your price" });
  const chart = el("div", { class: "desk-chart" });
  const draw = () => chart.replaceChildren(dots(past, { low, high, price: Number(box.value), resale }));
  slide.addEventListener("input", () => { box.value = slide.value; draw(); });
  box.addEventListener("input", () => { slide.value = box.value; draw(); });
  const go = el("button", { class: "primary", onclick: () => { for (const item of [go, box, slide]) item.disabled = true; done([Number(box.value)]); } }, "Name this price");
  draw();
  return el("div", { class: "deal-table" }, el("p", {}, "You sell each crate on for ", el("b", {}, dollars(resale)), "."), chart, slide, el("div", { class: "row" }, el("label", { class: "field" }, "Your price, in dollars ", box), go));
}

// One dot for each farmer, stacked where secrets are the same or a dollar apart.
function dots(past, { low, high, price, resale }) {
  const [width, height, foot] = [860, 170, 146];
  const x = (value) => 14 + ((value - low) / (high - low)) * (width - 28);
  const chart = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": "Last year's secret prices, with yours" });
  chart.append(svg("line", { class: "zero", x1: 0, x2: width, y1: foot, y2: foot }));
  for (let value = Math.ceil(low / 10) * 10; value <= high; value += 10) chart.append(svg("text", { x: x(value), y: height - 6, "text-anchor": "middle" }, `$${value}`));
  const piles = {};
  for (const secret of [...past].sort((a, b) => a - b)) {
    const spot = Math.floor(secret / 2) * 2;
    piles[spot] = (piles[spot] || 0) + 1;
    chart.append(svg("circle", { class: secret <= price ? "sells" : "keeps", cx: x(spot + 0.5), cy: foot - 2 - 11 * piles[spot] + 5, r: 4.5 }, svg("title", {}, `$${secret}`)));
  }
  for (const [value, name, text] of [[resale, "resale", "You sell on"], [price, "price", "Your price"]]) {
    if (value < low || value > high) continue;
    const right = x(value) > width - 110;
    chart.append(svg("line", { class: `at ${name}`, x1: x(value), x2: x(value), y1: 4, y2: foot }), svg("text", { class: `at ${name}`, x: x(value) + (right ? -6 : 6), y: name === "price" ? 14 : 30, "text-anchor": right ? "end" : "start" }, text));
  }
  return chart;
}

function walkRound({ rates, most }, done) {
  const kinds = ["dollars", ...Object.keys(rates).filter((kind) => kind !== "dollars")];
  const walk = ["dollars"];
  const amount = () => walk.slice(1).reduce((money, kind, at) => money * rates[walk[at]][kind], 1000);
  const say = (value) => value.toLocaleString("en-AU", { maximumFractionDigits: 2 });
  const path = el("div", { class: "row walk", "aria-live": "polite" });
  const choices = el("div", { class: "row" });
  const table = el("table", { class: "rates" }, el("thead", {}, el("tr", {}, el("th", {}, "For one of these, you get"), kinds.map((kind) => el("th", { class: "num" }, kind)))),
    el("tbody", {}, kinds.map((give) => el("tr", {}, el("th", { scope: "row" }, give), kinds.map((get) => el("td", { class: "num" }, give === get ? "–" : String(rates[give][get])))))));
  function draw(over = false) {
    const here = walk.at(-1);
    const left = most - walk.length + 1;
    path.replaceChildren(...walk.flatMap((kind, at) => [at && icon("next"), el("span", { class: "tag" }, kind)]).filter(Boolean), el("b", {}, `${say(amount())} ${here}`), el("span", { class: "quiet" }, over ? "" : `${plural(left, "swap")} left`));
    [...table.querySelectorAll("tbody tr")].forEach((row, at) => row.classList.toggle("live", !over && kinds[at] === here));
    choices.replaceChildren(...(over ? [] : [...kinds.filter((kind) => kind !== here).map((kind) => el("button", { disabled: !left, onclick: () => { walk.push(kind); draw(); } }, `Swap for ${kind}`)),
      el("button", { disabled: walk.length < 2, onclick: () => { walk.pop(); draw(); } }, "Undo"),
      el("button", { class: "primary", disabled: here !== "dollars", onclick: () => { draw(true); done([walk]); } }, walk.length < 2 ? "Stay at home" : "Go home with this")]));
  }
  draw();
  return el("div", { class: "deal-table" }, el("div", { class: "scroll" }, table), path, choices);
}

function makeMarket({ cards, guesses }, done) {
  const answers = [];
  const trades = [];
  const hand = el("div", { class: "row cards" });
  const log = el("ul", { class: "log", "aria-live": "polite" });
  const bid = el("input", { type: "number", step: 0.5 });
  const ask = el("input", { type: "number", step: 0.5 });
  const warn = el("p", { class: "warn" });
  const give = el("button", { class: "primary", onclick: quote }, "Give her these prices");
  const controls = el("div", { class: "row" }, el("label", { class: "field" }, "You'd pay ", bid), el("label", { class: "field" }, "You'd sell at ", ask), give);
  const draw = (turned) => hand.replaceChildren(...cards.map((card, at) => el("span", { class: `playing ${at < turned ? "up" : ""}`, "aria-label": at < turned ? String(card) : "Face down" }, at < turned ? String(card) : "?")));
  function quote() {
    const [low, high] = [bid.valueAsNumber, ask.valueAsNumber];
    const wrong = Number.isNaN(low) || Number.isNaN(high) ? "Give both prices." : low >= high ? "Your bid has to be the lower one." : high - low > 4 ? "They can be at most 4 apart." : "";
    warn.textContent = wrong;
    if (wrong) return;
    const guess = guesses[answers.length];
    answers.push([low, high]);
    if (guess > high) trades.push({ sold: true, price: high });
    else if (guess < low) trades.push({ sold: false, price: low });
    log.append(el("li", {}, `${low} and ${high}: `, guess > high ? `she guesses ${guess}, so she buys from you at ${high}.` : guess < low ? `she guesses ${guess}, so she sells to you at ${low}.` : `she guesses ${guess} and doesn't trade.`));
    if (answers.length < guesses.length) { draw(answers.length); bid.focus(); return; }
    const total = cards.reduce((sum, card) => sum + card, 0);
    draw(cards.length);
    controls.hidden = true;
    log.append(el("li", {}, el("b", {}, `The total is ${total}. `), trades.map(({ sold, price }) => `${sold ? "Sold" : "Bought"} at ${price}: ${dollars(sold ? price - total : total - price)}`).join(", ")));
    done(answers);
  }
  draw(0);
  return el("div", { class: "deal-table" }, hand, controls, warn, log);
}

function sellVan({ low, high, offers }, done) {
  let at = 0;
  const line = el("div", { class: "offer-line", role: "img", "aria-label": `Offers run from ${dollars(low)} to ${dollars(high)}` });
  const text = el("p", { "aria-live": "polite" });
  const buttons = el("div", { class: "row" });
  const spot = (offer) => `left:${(100 * (offer - low)) / (high - low)}%`;
  function draw(sold) {
    const shown = sold === undefined ? at + 1 : offers.length;
    line.replaceChildren(el("small", {}, dollars(low)), el("small", {}, dollars(high)), ...offers.slice(0, shown).map((offer, index) =>
      el("i", { class: index === (sold ?? at) ? "now" : index > at ? "later" : "", style: spot(offer), title: `Buyer ${index + 1}: ${dollars(offer)}` })));
    if (sold !== undefined) { text.replaceChildren(`Sold to buyer ${sold + 1} for `, el("b", {}, dollars(offers[sold])), offers.length > sold + 1 ? ". The hollow marks are the buyers you didn't meet." : "."); buttons.replaceChildren(); return; }
    const left = offers.length - at - 1;
    text.replaceChildren(`Buyer ${at + 1} offers `, el("b", {}, dollars(offers[at])), left ? `. ${plural(left, "more buyer")} to come.` : ". Nobody comes after this one.");
    buttons.replaceChildren(...[el("button", { class: "primary", onclick: () => close(at) }, "Sell"), left && el("button", { onclick: () => { at += 1; draw(); } }, "Wait")].filter(Boolean));
  }
  function close(sold) {
    draw(sold);
    done(offers.slice(0, -1).map((_, index) => index === sold));
  }
  draw();
  return el("div", { class: "deal-table" }, line, text, buttons);
}

function placeBets({ bets, won }, done) {
  let money = 100;
  const answers = [];
  const text = el("p", { "aria-live": "polite" });
  const slide = el("input", { type: "range", min: 0, max: 100, value: 0, "aria-label": "Part of your money, in percent" });
  const go = el("button", { class: "primary", onclick: bet });
  const log = el("table", {}, el("thead", {}, el("tr", {}, ["Bet", "Chance", "Pays", "You put on", "Result", "Money"].map((name, at) => el("th", { class: at ? "num" : "" }, name)))), el("tbody"));
  const label = () => { go.textContent = slide.value === "0" ? "Skip this one" : `Bet ${slide.value}%, ${dollars(Math.round(money * slide.value) / 100)}`; };
  slide.addEventListener("input", label);
  function draw() {
    const [chance, pays] = bets[answers.length];
    text.replaceChildren(`Bet ${answers.length + 1} of ${bets.length}. You have `, el("b", {}, dollars(Math.round(money * 100) / 100)), ". You win ", el("b", {}, `${Math.round(chance * 100)}%`), " of the time, and then every dollar earns you another ", el("b", {}, dollars(pays)), ".");
    label();
  }
  function bet() {
    const at = answers.length;
    const part = Number(slide.value) / 100;
    answers.push(part);
    money *= won[at] ? 1 + part * bets[at][1] : 1 - part;
    log.tBodies[0].prepend(el("tr", {}, el("td", {}, String(at + 1)), el("td", { class: "num" }, `${Math.round(bets[at][0] * 100)}%`), el("td", { class: "num" }, dollars(bets[at][1])), el("td", { class: "num" }, `${slide.value}%`),
      el("td", { class: `num ${part ? (won[at] ? "good" : "warn") : "quiet"}` }, won[at] ? "Won" : "Lost"), el("td", { class: "num" }, dollars(Math.round(money * 100) / 100))));
    if (answers.length < bets.length) { draw(); return; }
    text.replaceChildren("That was the last one. You have ", el("b", {}, dollars(Math.round(money * 100) / 100)), ".");
    slide.hidden = go.hidden = true;
    done(answers);
  }
  draw();
  return el("div", { class: "deal-table" }, text, slide, el("div", { class: "row" }, go), log);
}

const DAY_NAMES = { Mon: "Monday", Tue: "Tuesday", Wed: "Wednesday", Thu: "Thursday", Fri: "Friday", Sat: "Saturday", Sun: "Sunday" };

function bakeLoaves({ past, day, cost, price, leftover }, done) {
  const most = Math.ceil((Math.max(...past.map(([, wanted]) => wanted)) + 5) / 10) * 10;
  const box = el("input", { type: "number", min: 0, max: 1000, value: Math.round(most / 2), "aria-label": "Loaves to bake" });
  const slide = el("input", { type: "range", min: 0, max: most, value: box.value, "aria-label": "Loaves to bake" });
  const chart = el("div", { class: "desk-chart" });
  const draw = () => chart.replaceChildren(week(past, { day, most, baked: Number(box.value) }));
  slide.addEventListener("input", () => { box.value = slide.value; draw(); });
  box.addEventListener("input", () => { slide.value = box.value; draw(); });
  const go = el("button", { class: "primary", onclick: () => { for (const item of [go, box, slide]) item.disabled = true; done([Number(box.value)]); } }, "Bake these");
  draw();
  return el("div", { class: "deal-table" }, el("p", {}, "Tomorrow is ", el("b", {}, DAY_NAMES[day]), ". A loaf costs ", el("b", {}, dollars(cost)), " to bake and sells for ", el("b", {}, dollars(price)), ". The pig farmer pays ", el("b", {}, dollars(leftover)), " for one that's left over."),
    chart, slide, el("div", { class: "row" }, el("label", { class: "field" }, "Loaves to bake ", box), go));
}

// One column for each day of the week, and one dot for each week.
function week(past, { day, most, baked }) {
  const [width, height, top, foot, left] = [860, 230, 12, 200, 40];
  const names = Object.keys(DAY_NAMES);
  const step = (width - left) / names.length;
  const y = (value) => foot - (value / most) * (foot - top);
  const chart = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": "Loaves wanted on each day of the last eight weeks, with your number" });
  chart.append(svg("rect", { class: "tomorrow", x: left + step * names.indexOf(day) + 4, y: 0, width: step - 8, height, rx: 10 }), svg("line", { class: "zero", x1: left, x2: width, y1: foot, y2: foot }));
  for (let value = 0; value <= most; value += most > 100 ? 50 : 20) chart.append(svg("text", { x: left - 8, y: y(value) + 4, "text-anchor": "end" }, String(value)));
  names.forEach((name, at) => chart.append(svg("text", { x: left + step * (at + 0.5), y: height - 10, "text-anchor": "middle" }, name)));
  past.forEach(([name, wanted], at) => chart.append(svg("circle", { class: wanted <= baked ? "sells" : "keeps", cx: left + step * (names.indexOf(name) + 0.2 + (0.6 * Math.floor(at / 7)) / 7), cy: y(wanted), r: 4.5 }, svg("title", {}, `${DAY_NAMES[name]}: ${wanted}`))));
  if (baked <= most) chart.append(svg("line", { class: "at price", x1: left, x2: width, y1: y(baked), y2: y(baked) }));
  return chart;
}

function runBattery({ prices, size, rate, wear }, done) {
  const plan = prices.map(() => 0);
  const [high, low] = [Math.max(...prices), Math.min(0, ...prices)];
  const tall = 130 / (high - low);
  const columns = prices.map((price, hour) => {
    const change = (by) => () => { plan[hour] += by; draw(); };
    const parts = { bar: el("i", { style: `height:${Math.max(1, Math.abs(price) * tall)}px;top:${(high - Math.max(price, 0)) * tall}px` }), more: el("button", { onclick: change(1), "aria-label": `Hour ${hour}: buy one more` }, "+"),
      units: el("b"), less: el("button", { onclick: change(-1), "aria-label": `Hour ${hour}: sell one more` }, "−"), level: el("i") };
    parts.box = el("div", { class: "hour" }, el("small", {}, String(hour)), el("div", { class: "hour-price" }, parts.bar), el("span", { class: price < 0 ? "good" : "" }, price < 0 ? `−${-price}` : String(price)), parts.more, parts.units, parts.less, el("div", { class: "hour-level" }, parts.level));
    return parts;
  });
  const text = el("p", { "aria-live": "polite" });
  const go = el("button", { class: "primary", onclick: () => { draw(true); done([plan]); } }, "Run this plan");
  const clear = el("button", { onclick: () => { plan.fill(0); draw(); } }, "Start over");
  function draw(over = false) {
    let held = 0;
    let made = 0;
    let wrong = "";
    plan.forEach((units, hour) => {
      const { box, more, less, units: shown, level } = columns[hour];
      held += units;
      made -= units * prices[hour] + Math.max(0, -units) * wear;
      if (!wrong && held > size) wrong = `After hour ${hour} the battery would hold ${held}, and it only holds ${size}.`;
      if (!wrong && held < 0) wrong = `In hour ${hour} you'd sell more than the battery holds by then.`;
      box.className = `hour ${units > 0 ? "buys" : units < 0 ? "sells" : ""} ${held < 0 || held > size ? "wrong" : ""}`;
      shown.textContent = units > 0 ? `+${units}` : units < 0 ? `−${-units}` : "·";
      level.style.height = `${(100 * Math.min(size, Math.max(0, held))) / size}%`;
      level.parentElement.title = `${held} of ${size} after hour ${hour}`;
      more.disabled = over || units >= rate;
      less.disabled = over || units <= -rate;
    });
    text.className = wrong ? "warn" : "";
    text.replaceChildren(wrong || el("span", {}, "This plan makes ", el("b", {}, dollars(made)), held ? `, and leaves ${plural(held, "unit")} in the battery at midnight.` : "."));
    go.disabled = over || Boolean(wrong);
    clear.disabled = over;
  }
  draw();
  return el("div", { class: "deal-table" }, el("p", {}, "The battery holds ", el("b", {}, plural(size, "unit")), ", and at most ", el("b", {}, plural(rate, "unit")), " can go in or out in an hour. Every unit you sell costs you ", el("b", {}, dollars(wear)), " in wear."),
    el("div", { class: "scroll" }, el("div", { class: "hours" }, columns.map(({ box }) => box))), el("p", { class: "quiet" }, "Each column is an hour, with its price in dollars. + buys a unit and − sells one. The bar at the bottom is how full the battery is."), text, el("div", { class: "row" }, go, clear));
}

function writeBid({ guess, spread, cuts, worth, theirs }, done) {
  const bids = cuts.map((cut, at) => theirs[at] - cut);
  const [low, high] = [guess - 2 * spread, guess + 2 * spread];
  const box = el("input", { type: "number", min: 0, value: guess, "aria-label": "Your bid" });
  const slide = el("input", { type: "range", min: low, max: high, value: guess, "aria-label": "Your bid" });
  const chart = el("div", { class: "desk-chart" });
  const log = el("ul", { class: "log", "aria-live": "polite" });
  const draw = (over = false) => chart.replaceChildren(jar({ low, high, guess, spread, bid: Number(box.value), worth, bids, over }));
  slide.addEventListener("input", () => { box.value = slide.value; draw(); });
  box.addEventListener("input", () => { slide.value = box.value; draw(); });
  const go = el("button", { class: "primary", onclick: () => {
    for (const item of [go, box, slide]) item.disabled = true;
    const mine = Number(box.value);
    const best = Math.max(...bids);
    draw(true);
    log.append(el("li", {}, `The others bid ${bids.map(dollars).join(", ")}.`), el("li", {}, mine > best
      ? `You win and pay ${dollars(mine)}. The jar holds ${dollars(worth)}, so you ${worth >= mine ? "make" : "lose"} ${dollars(Math.abs(worth - mine))}.`
      : `You don't win. The jar holds ${dollars(worth)}, so the winner ${worth >= best ? "makes" : "loses"} ${dollars(Math.abs(worth - best))}.`));
    done([mine]);
  } }, "Hand in this bid");
  draw();
  return el("div", { class: "deal-table" }, el("p", {}, "You guess ", el("b", {}, dollars(guess)), ". Everybody's guess is up to ", el("b", {}, dollars(spread)), " too high or too low, and every amount in between is equally likely. ",
    cuts.length > 1 ? `The ${cuts.length} others take ` : "The one other buyer takes ", el("b", {}, cuts.map(dollars).join(", ")), " off their guesses."),
  chart, slide, el("div", { class: "row" }, el("label", { class: "field" }, "Your bid, in dollars ", box), go), log);
}

// What the jar could hold, your guess and your bid. Afterwards, what it held and what the others bid.
function jar({ low, high, guess, spread, bid, worth, bids, over }) {
  const [width, height, foot] = [860, 140, 84];
  const x = (value) => 14 + ((Math.min(high, Math.max(low, value)) - low) / (high - low)) * (width - 28);
  const chart = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": "What the jar could hold, your guess and your bid" });
  chart.append(svg("rect", { class: "could", x: x(guess - spread), y: foot - 26, width: x(guess + spread) - x(guess - spread), height: 26 }), svg("text", { x: x(guess), y: foot - 9, "text-anchor": "middle" }, "What the jar could hold"), svg("line", { class: "zero", x1: 0, x2: width, y1: foot, y2: foot }));
  for (const [value, anchor] of [[low, "start"], [guess - spread, "middle"], [guess, "middle"], [guess + spread, "middle"], [high, "end"]]) chart.append(svg("text", { x: x(value), y: foot + 20, "text-anchor": anchor }, dollars(value)));
  if (over) {
    bids.forEach((value) => chart.append(svg("circle", { class: "keeps", cx: x(value), cy: foot, r: 6 }, svg("title", {}, `Another buyer bid ${dollars(value)}`))));
    chart.append(svg("circle", { class: "sells", cx: x(worth), cy: foot, r: 6 }, svg("title", {}, `The jar holds ${dollars(worth)}`)));
    chart.append(svg("text", { x: 14, y: height - 8 }, "Green is what the jar holds. Grey is what the others bid."));
  }
  const right = x(bid) > width - 90;
  chart.append(svg("line", { class: "at price", x1: x(bid), x2: x(bid), y1: 6, y2: foot }), svg("text", { class: "at price", x: x(bid) + (right ? -6 : 6), y: 18, "text-anchor": right ? "end" : "start" }, "Your bid"));
  return chart;
}

function guessTomorrow({ past }, done) {
  const most = Math.ceil((Math.max(...past) + 25) / 20) * 20;
  const box = el("input", { type: "number", min: 0, max: 1000, value: Math.round(most / 2), "aria-label": "Your guess" });
  const slide = el("input", { type: "range", min: 0, max: most, value: box.value, "aria-label": "Your guess" });
  const chart = el("div", { class: "desk-chart" });
  const draw = () => {
    const [width, height, top, foot, left] = [860, 220, 10, 192, 40];
    const step = (width - left) / (past.length + 1);
    const y = (value) => foot - (Math.min(most, value) / most) * (foot - top);
    const picture = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": "How many people came on each of the last forty days, with your guess for tomorrow" });
    for (let value = 0; value <= most; value += most > 120 ? 50 : 20) picture.append(svg("text", { x: left - 8, y: y(value) + 4, "text-anchor": "end" }, String(value)));
    picture.append(svg("rect", { class: "tomorrow", x: left + step * past.length, y: 0, width: step, height: foot, rx: 4 }), svg("line", { class: "zero", x1: left, x2: width, y1: foot, y2: foot }));
    past.forEach((came, day) => picture.append(svg("rect", { class: "came", x: left + step * day + 3, y: y(came), width: step - 6, height: foot - y(came), rx: 2 }, svg("title", {}, `${plural(past.length - day, "day")} ago: ${came}`))));
    picture.append(svg("text", { x: left, y: height - 8 }, "40 days ago"), svg("text", { x: width, y: height - 8, "text-anchor": "end" }, "Tomorrow"),
      svg("line", { class: "at price", x1: left + step * (past.length - 6), x2: width, y1: y(Number(box.value)), y2: y(Number(box.value)) }));
    chart.replaceChildren(picture);
  };
  slide.addEventListener("input", () => { box.value = slide.value; draw(); });
  box.addEventListener("input", () => { slide.value = box.value; draw(); });
  const go = el("button", { class: "primary", onclick: () => { for (const item of [go, box, slide]) item.disabled = true; done([Number(box.value)]); } }, "Tell her this");
  draw();
  return el("div", { class: "deal-table" }, chart, slide, el("div", { class: "row" }, el("label", { class: "field" }, "People tomorrow ", box), go));
}

const HANDS = ["rock", "paper", "scissors"];

function playHands({ moves }, done) {
  const answers = [];
  let money = 0;
  const table = el("table", { class: "hands" }, ["You", "They", ""].map((name) => el("tr", {}, el("th", { scope: "row" }, name), moves.map(() => el("td")))));
  const text = el("p", { "aria-live": "polite" });
  const buttons = HANDS.map((move) => el("button", { onclick: () => choose(move) }, move[0].toUpperCase() + move.slice(1)));
  const say = (before = "") => text.replaceChildren(before, answers.length < moves.length ? `Round ${answers.length + 1} of ${moves.length}. ` : "That was the last round. ", "You're ", el("b", {}, money < 0 ? `${dollars(-money)} down` : `${dollars(money)} up`), ".");
  function choose(mine) {
    const at = answers.length;
    const theirs = moves[at];
    const ahead = (HANDS.indexOf(mine) - HANDS.indexOf(theirs) + 3) % 3;
    answers.push(mine);
    money += [0, 1, -1][ahead];
    [mine, theirs, ["draw", "won", "lost"][ahead]].forEach((word, row) => {
      const cell = table.rows[row].cells[at + 1];
      cell.textContent = row < 2 ? word[0].toUpperCase() : ["·", "+", "−"][ahead];
      cell.title = word;
      cell.className = row === 2 ? ["quiet", "good", "warn"][ahead] : "";
    });
    say(`They play ${theirs}, so ${["it's a draw", "you win", "you lose"][ahead]}. `);
    if (answers.length === moves.length) { for (const button of buttons) button.disabled = true; done(answers); }
  }
  say();
  return el("div", { class: "deal-table" }, el("div", { class: "scroll" }, table), text, el("div", { class: "row" }, buttons), el("p", { class: "quiet" }, "R is rock, P is paper and S is scissors."));
}

function shareMoney({ results }, done) {
  const sums = (days) => days.reduce((line, value) => [...line, line.at(-1) + value], [0]);
  const lines = results.map(sums);
  // Each line fills its own box, so that teams with small days can be compared by shape.
  const picture = (line, name) => {
    const reach = Math.max(1, ...line.map(Math.abs));
    const y = (value) => 40 - (value / reach) * 36;
    return svg("svg", { viewBox: "0 0 360 80", preserveAspectRatio: "none", role: "img", "aria-label": name }, svg("line", { class: "zero", x1: 0, x2: 360, y1: 40, y2: 40 }),
      svg("polyline", { class: "trace", points: line.map((value, day) => `${(6 * day).toFixed(1)},${y(value).toFixed(1)}`).join(" ") }));
  };
  const usual = (days) => {
    const middle = days.reduce((sum, value) => sum + value, 0) / days.length;
    return `±$${Math.sqrt(days.reduce((sum, value) => sum + (value - middle) ** 2, 0) / days.length).toFixed(1)}`;
  };
  const slides = results.map((_, team) => el("input", { type: "range", min: 0, max: 100, value: 50, "aria-label": `Team ${"ABCDE"[team]}'s share` }));
  const shown = results.map(() => el("b"));
  const firm = el("div", { class: "team-line firm" });
  const bumps = el("small");
  const go = el("button", { class: "primary", onclick: () => { for (const item of [go, ...slides]) item.disabled = true; done([parts()]); } }, "Share it like this");
  const parts = () => {
    const values = slides.map((slide) => Number(slide.value));
    const total = values.reduce((sum, value) => sum + value, 0);
    return values.map((value) => (total ? value / total : 0));
  };
  function draw() {
    const now = parts();
    now.forEach((part, team) => { shown[team].textContent = `${Math.round(100 * part)}%`; });
    const days = results[0].map((_, day) => now.reduce((sum, part, team) => sum + part * results[team][day], 0));
    firm.replaceChildren(picture(sums(days), "The whole firm with this split"));
    bumps.textContent = usual(days);
    go.disabled = !now.some(Boolean);
  }
  for (const slide of slides) slide.addEventListener("input", draw);
  draw();
  return el("div", { class: "deal-table" }, el("div", { class: "teams" }, results.flatMap((_, team) => [el("span", {}, `Team ${"ABCDE"[team]}`, el("small", {}, usual(results[team]))), el("div", { class: "team-line" }, picture(lines[team], `Team ${"ABCDE"[team]}'s results, added up`)), slides[team], shown[team]]),
    el("span", {}, "Your firm", bumps), firm, el("span", { class: "quiet" }, "These sixty days with your split"), el("span")), el("p", { class: "quiet" }, "The small number is how much a usual day is off that team's average, in dollars for every $1,000. Every line fills its own box, so look at the number for the size and at the line for the shape."), el("div", { class: "row" }, go));
}
