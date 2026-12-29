// The Desk's shell: its sections and the upgrades.

import { REOPEN, api, el, icon, label, plural, tag, toast } from "./ui.js";
import { refreshStanding } from "./main.js";
import { tradingFloor } from "./floor.js";
import { showResults } from "./results.js";
import { showRounds } from "./rounds.js";
import { showQuotes } from "./quotes.js";
import { showClients } from "./clients.js";
import { showOptions } from "./options.js";
import { showCrosses } from "./crosses.js";
import { showDeals } from "./deals.js";

const SECTIONS = {
  trade: { title: "Trade", heading: "Desk", about: "Training is where you build tools. Here they trade a made-up market, one new price every millisecond." },
  crosses: { title: "Two exchanges", heading: "Two exchanges", about: "Buy on one exchange and sell on the other, before their prices agree again.", when: (info) => info.game.parts.some((part) => part.id === "scanner" && part.installed) },
  quotes: { title: "Quotes", heading: "Make a market", about: "Set your own two prices, one to buy at and one to sell at, and let customers come to you.", when: (info) => info.game.owned.includes("maker") },
  clients: { title: "Clients", heading: "Client orders", about: "Trade a big order for somebody else without pushing the price away.", when: (info) => info.game.owned.includes("clients") },
  options: { title: "Options", heading: "Options desk", about: "Your own formula finds options with the wrong price. Then keep the share price from spoiling it.", when: (info) => info.game.owned.includes("options") },
  results: { title: "Results", heading: "Results", about: "Every real day your desk has traded, good and bad.", when: (info) => info.days_traded > 0 },
  rounds: { title: "Rounds", heading: "Rounds", about: "Your strategy against other firms, all on the same days. Winning a round opens the next one.", when: (info) => info.rounds_open },
  deals: { title: "Side deals", heading: "Side deals", about: "Small puzzles about money. Answer one by hand, then write code that answers them all.", when: (info) => info.deals_open },
  upgrades: { title: "Upgrades", heading: "Upgrades", about: "Each upgrade changes how the desk trades. Some you write yourself in Training, and some you buy with credits." },
};

// Links to the sections that are open so far.
export const deskNav = (info, section) => el("nav", { class: "segment", "aria-label": "Desk" },
  Object.entries(SECTIONS).filter(([id, item]) => id === section || !item.when || item.when(info)).map(([id, item]) =>
    el("a", { class: "pill button", href: id === "trade" ? "#/desk" : `#/desk/${id}`, "aria-current": id === section ? "page" : null }, item.title)));

export function deskHead(info, section) {
  const { heading, about } = SECTIONS[section];
  return el("header", { class: "desk-top" },
    el("div", {}, el("h1", {}, heading), el("p", { class: "quiet" }, about)), el("div", { class: "row" }, deskNav(info, section)));
}

export async function showDesk(page, path) {
  const [wanted] = path;
  page.className = "desk-page";
  if (wanted === "results") return showResults(page);
  if (wanted === "rounds") return showRounds(page, path[1]);
  if (wanted === "deals") return showDeals(page, path.slice(1));
  const jobs = { quotes: showQuotes, clients: showClients, options: showOptions, crosses: showCrosses };
  if (wanted in jobs) return jobs[wanted](page, path.slice(1));
  const info = await api("/api/desk");
  if (!info.inputs) throw new Error(REOPEN);     // an older server is still running
  refreshStanding(info.game);
  if (wanted === "upgrades") { drawShop(page, deskHead(info, "upgrades"), info.game); return null; }
  return tradingFloor(page, deskHead(info, "trade"), info, path);
}

// ---------- upgrades ----------

function drawShop(page, head, game) {
  const price = (item) => tag(plural(item.price, "credit"));
  const actions = {
    owned: () => [tag("Owned", "green")],
    soon: (item) => [tag("Coming soon"), price(item)],
    locked: (item) => [price(item), el("span", { class: "quiet" }, item.need)],
    short: (item) => [price(item), el("span", { class: "quiet" }, `${item.price - game.credits} more needed`)],
    open: (item) => [el("button", { class: "primary", onclick: async (event) => {
      event.currentTarget.disabled = true;
      try {
        const latest = await api("/api/desk/buy", { upgrade: item.id });
        toast(`${item.title} is on your desk.`);
        refreshStanding(latest);
        drawShop(page, head, latest);
      } catch (error) { toast(error.message); drawShop(page, head, game); }
    } }, `Buy for ${plural(item.price, "credit")}`)],
  };
  const started = (part) => game.units.some((unit) => unit.id === part.unit && ["open", "complete"].includes(unit.status));
  const written = (part) => (part.installed
    ? [tag("On your desk", "green"), el("a", { href: `#/unit/${part.unit}/${part.step}` }, "Your code")]
    : started(part) ? [el("a", { class: "button", href: `#/unit/${part.unit}/${part.step}` }, `Build it: ${part.problem}`), el("span", { class: "quiet" }, `In ${part.topic}`)]
      : [el("span", { class: "quiet" }, part.unit ? `In the topic “${part.topic}”, which opens later` : "Coming soon")]);
  const card = (item, kind, foot) => el("article", { class: `card item ${kind}` }, icon(item.icon), el("h2", {}, item.title), el("p", {}, label(item.benefit)),
    item.opens_title && el("p", { class: "quiet" }, `Opens “${item.opens_title}” in Training${item.opens_ready ? "" : ", lessons coming soon"}.`),
    el("div", { class: "row" }, foot));
  // What's within reach comes first. The rest waits behind a button, so the page starts short.
  const shelf = (near, far) => [
    el("section", { class: "shop" }, near),
    far.length ? el("details", { class: "further" }, el("summary", {}, `Further on (${far.length})`), el("section", { class: "shop" }, far)) : null];
  const partCard = (part) => card(part, part.installed ? "owned" : started(part) ? "open" : "soon", written(part));
  const itemCard = (item) => card(item, item.status, actions[item.status](item));
  const nextUp = game.upgrades.filter((item) => ["locked", "soon"].includes(item.status)).slice(0, 2);
  const inReach = (item) => ["owned", "open", "short"].includes(item.status) || nextUp.includes(item);
  page.replaceChildren(head,
    el("h2", {}, "Write it yourself"),
    ...shelf(game.parts.filter((part) => part.installed || started(part)).map(partCard), game.parts.filter((part) => !part.installed && !started(part)).map(partCard)).filter(Boolean),
    el("h2", {}, "Buy it"),
    el("div", { class: "row" }, tag(plural(game.credits, "credit"), "yellow"),
      el("span", { class: "quiet" }, "Every XP you earn in Training also pays 1 credit. Buying never lowers your XP or rank.")),
    ...shelf(game.upgrades.filter(inReach).map(itemCard), game.upgrades.filter((item) => !inReach(item)).map(itemCard)).filter(Boolean));
}
