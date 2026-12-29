// Rounds: the player's strategy against other firms, on days nobody has seen.

import { api, el, cents, icon, money, plural, tag } from "./ui.js";
import { refreshStanding } from "./main.js";
import { deskHead } from "./desk.js";
import { explain } from "./problems.js";

const PLACES = ["", "1st", "2nd", "3rd"];
const nth = (place) => PLACES[place] || `${place}th`;
const DAY_TIME = 550;     // how long each day of the race takes to show, in ms

export async function showRounds(page, wanted) {
  let info = await api("/api/desk/rounds");
  refreshStanding(info.game);
  const { kinds, limits } = info;
  const tools = info.game.tools.filter((tool) => tool.installed);
  // What each kind of round is about: the player's strategy, their quotes, or their code for one of the other jobs.
  const isWritten = ({ job }) => { const { saved, starter } = info.strategies[job]; return saved !== null && saved !== starter; };
  const JOBS = {
    trade: { house: "House rule", mine: "My strategy", page: "#/desk", where: "Write your strategy on the Trade page", fees: "None", line: true,
      limit: (round) => `${round.big ? limits.big : limits.small} shares either way${round.big ? ", and large orders use up the best prices" : ". Anything more your strategy asks for is cut to that"}` },
    quotes: { house: "House quotes", mine: "My quotes", page: "#/desk/quotes", where: "Write your prices on the Quotes page", tag: "For your quotes", fees: "None. The exchange is glad to have you", line: true,
      limit: () => `${limits.quotes} shares either way` },
    crosses: { house: "Every gap", mine: "My code", page: "#/desk/crosses", where: "Write your code on the Two exchanges page", tag: "For two exchanges", fees: "1¢ a share for every order, as always here",
      limit: () => `${limits.crosses} shares for each gap` },
    clients: { house: "Even split", mine: "My code", page: "#/desk/clients", where: "Write your code on the Clients page", tag: "For client orders", fees: "The client pays every firm the same",
      limit: () => "The whole order has to be done by the end of the day" },
  };
  let chosen = info.rounds.find((round) => round.id === wanted) || info.rounds.find((round) => !round.won_at && !round.missing.length) || info.rounds[0];
  let race = null;

  const list = el("nav", { class: "card flush round-list", "aria-label": "Rounds" });
  const detail = el("div", { class: "round-detail" });
  const trader = el("select");
  const line = el("select", { disabled: !tools.length }, tools.length ? tools.map((tool) => el("option", { value: tool.id }, tool.title)) : el("option", {}, "None built yet"));
  const size = el("input", { type: "number", min: 2, max: 100, value: 20 });
  const out = el("div", { class: "race", "aria-live": "polite" });
  page.replaceChildren(deskHead(info, "rounds"), el("div", { class: "rounds" }, list, detail));

  function drawList() {
    list.replaceChildren(el("ol", {}, info.rounds.map((round, at) => el("li", {}, el("a", { href: `#/desk/rounds/${round.id}`, "aria-current": round === chosen ? "page" : null },
      icon(round.won_at ? "check" : round.missing.length ? "lock" : "play"),
      el("span", {}, `${at + 1}. ${round.title}`, el("small", {}, round.won_at ? `Won, best place ${nth(round.best)}` : round.tries ? `Best so far ${nth(round.best)}` : round.missing.length ? "Not open yet" : "Open")))))));
  }

  // The kinds of day in a round, such as “4 quiet days and 1 one-way day”.
  function programme(round) {
    const count = {};
    for (const kind of round.days) count[kind] = (count[kind] || 0) + round.products.length;
    return Object.entries(count).map(([kind, times]) => plural(times, kinds[kind].toLowerCase())).join(", ").replace(/, ([^,]*)$/, " and $1");
  }

  function drawDetail() {
    const round = chosen;
    const written = isWritten(round);
    const names = JOBS[round.job];
    trader.replaceChildren(...(round.own_only ? [] : [el("option", { value: "house", selected: !written }, names.house)]),
      el("option", { value: "mine", disabled: !written, selected: written }, written ? names.mine : `${names.mine} (not written yet)`));
    const enter = el("button", { class: "primary", disabled: Boolean(round.missing.length) || (round.own_only && !written), onclick: () => compete(round, enter) }, round.tries ? "Try again" : "Enter the round");
    detail.replaceChildren(
      el("section", { class: "card contest" },
        el("div", { class: "row" }, el("h2", {}, round.title), round.won_at && tag("Won", "green"), tag(`Pays ${plural(round.credits, "credit")}`, round.won_at ? "" : "yellow"), names.tag && tag(names.tag)),
        el("p", {}, round.brief),
        el("dl", {}, el("dt", {}, "Stocks"), el("dd", {}, round.products.join(", ")), el("dt", {}, "Days"), el("dd", {}, programme(round)),
          el("dt", {}, "Limit"), el("dd", {}, names.limit(round)),
          el("dt", {}, "Fees"), el("dd", {}, round.fees ? "Everyone pays them, worked out by your fee calculator" : names.fees),
          el("dt", {}, "To win"), el("dd", {}, round.place === 1 ? "Finish first" : `Finish ${nth(round.place)} or better out of ${Object.keys(round.firms).length + 1}`)),
        round.missing.length ? el("p", { class: "warn" }, `This round needs ${round.missing.join(" and ")} first. `, round.own_only && !written && el("a", { href: names.page }, names.where))
          : el("div", { class: "row" }, el("label", { class: "field" }, "Trader ", trader), names.line && [el("label", { class: "field" }, "Line ", line), el("label", { class: "field" }, "Window ", size)], enter,
            round.own_only && !written && el("a", { href: names.page }, names.where))),
      out,
      el("section", { class: "panel" }, el("h2", {}, "Who you're up against"),
        el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Firm"), el("th", {}, ""), el("th", { class: "num" }, round.job === "clients" ? "" : round.job === "quotes" ? "Delay" : "Order delay"))),
          el("tbody", {}, Object.values(round.firms).map((firm) => el("tr", {}, el("th", { scope: "row" }, firm.title), el("td", { class: "quiet" }, firm.about), el("td", { class: "num" }, firm.delay === null ? "" : `${firm.delay} ms`)))))));
    if (round.last && !race) showRace(round, round.last, false);
    else if (!race) out.replaceChildren();
  }

  async function compete(round, button) {
    button.disabled = true;
    clearInterval(race);
    out.replaceChildren(el("section", { class: "panel" }, el("p", { class: "quiet" }, "Everyone is trading…")));
    try {
      const mine = trader.value === "mine";
      const latest = mine ? (await api(round.job === "trade" ? "/api/desk" : `/api/desk/job/${round.job}`)).strategy : null;
      const reply = await api("/api/desk/round", { round: round.id, job: round.job, strategy: trader.value, tool: tools.length ? line.value : null, size: Number(size.value),
        ...(mine ? { code: latest.saved, based_on: latest.saved } : {}) });
      if (reply.problem) {
        out.replaceChildren(el("section", { class: "panel" }, el("p", { class: "warn" }, explain(reply.problem), " The round doesn't count.")));
        button.disabled = false;
        return;
      }
      info = await api("/api/desk/rounds");
      chosen = info.rounds.find((item) => item.id === round.id);
      showRace(chosen, reply, true, () => { race = null; refreshStanding(info.game); drawList(); drawDetail(); });
    } catch (error) {
      out.replaceChildren(el("section", { class: "panel" }, el("p", { class: "warn" }, error.message)));
      button.disabled = false;
    }
  }

  // The scoreboard after each day in turn, or straight at the end.
  function showRace(round, result, play, done) {
    const count = result.days.length;
    const totals = (row, days) => row.days.slice(0, days).reduce((sum, value) => sum + value, 0);
    const top = Math.max(1, ...result.table.flatMap((row) => row.days.map((_, at) => Math.abs(totals(row, at + 1)))));
    const title = el("h2");
    const body = el("tbody");
    const verdict = el("div", { class: "verdict" });
    out.replaceChildren(el("section", { class: "panel" }, title, el("table", { class: "scoreboard" }, body), verdict));
    const draw = (days) => {
      const over = days >= count;
      title.textContent = over ? `After ${plural(count, "day")}` : `Day ${days} of ${count}: ${kinds[result.days[days - 1].kind].toLowerCase()}, ${result.days[days - 1].product}`;
      const order = result.table.map((row) => ({ ...row, now: totals(row, days) })).sort((a, b) => b.now - a.now || (b.id === "you") - (a.id === "you"));
      body.replaceChildren(...order.map((row, at) => el("tr", { class: row.id === "you" ? "you" : "" }, el("td", { class: "num" }, nth(at + 1)), el("th", { scope: "row" }, row.title),
        el("td", { class: "share" }, el("i", { class: row.now < 0 ? "loss" : "", style: `width:${(100 * Math.abs(row.now)) / top}%` })), el("td", { class: "num" }, money(row.now)))));
      if (!over) return;
      const won = result.place <= round.place;
      verdict.replaceChildren(el("p", { class: won ? "good" : "" }, won ? `✓ You finished ${nth(result.place)}. ${round.place === 1 ? "The round is yours." : `That wins the round.`}${result.credits ? ` +${result.credits} credits` : ""}`
        : `You finished ${nth(result.place)}, and ${round.place === 1 ? "only 1st" : `${nth(round.place)} or better`} wins. Every try gets new days, so learn from these and enter again.`),
      el("table", {}, el("thead", {}, el("tr", {}, ["Your days", "Kind", "Stock"].map((name) => el("th", {}, name)), el("th", { class: "num" }, "You"), el("th", { class: "num" }, "Best rival"), el("th", {}, ""))),
        el("tbody", {}, result.days.map((day, at) => el("tr", {}, el("td", {}, `Day ${at + 1}`), el("td", {}, kinds[day.kind]), el("td", {}, day.product), el("td", { class: "num" }, cents(day.profit)),
          el("td", { class: "num" }, cents(Math.max(...result.table.filter((row) => row.id !== "you").map((row) => row.days[at])))), el("td", { class: "num" }, el("a", { href: round.job !== "trade" ? `#/desk/${round.job}/look/${day.product}/${day.kind}/${day.seed}/${round.id}` : `#/desk/look/${day.product}/${day.kind}/${day.seed}` }, "Look again")))))));
    };
    clearInterval(race);
    if (!play || matchMedia("(prefers-reduced-motion: reduce)").matches) { race = null; draw(count); done?.(); return; }
    let day = 1;
    draw(day);
    race = setInterval(() => {
      day += 1;
      if (day >= count) { clearInterval(race); race = null; }
      draw(day);
      if (day >= count) done?.();
    }, DAY_TIME);
  }

  drawList();
  drawDetail();
  return () => clearInterval(race);
}
