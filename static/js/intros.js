// Cards that explain something the first time it's there to use. One at a time, on the Trade page.

import { api, el, icon, label } from "./ui.js";

const INTROS = [
  { id: "real-days", when: (info) => info.game.tools.some((tool) => tool.installed) || info.strategy.history.some((entry) => entry.status === "ok"),
    title: "You can trade a real day",
    text: "So far you've practised. You can replay a practice market as often as you like, so a good result there may only mean that you know the market.\n\nA **real day** is a market nobody has seen before. You trade it once, and the result goes on your record, good or bad. Press **Trade a real day** when you're happy with your setup." },
  { id: "rounds", when: (info) => info.rounds_open, title: "Other firms have noticed you",
    text: "There's a new page called **Rounds**. Your desk trades a few days against other firms, all in the same markets, and a scoreboard shows who made the most.\n\nWinning a round pays credits and opens the next one. Every try gets new days, so there's nothing to learn by heart." },
  { id: "trips", when: (info) => info.days_traded > 0, title: "You can look at single trips",
    text: "Below the list of trades, there's a new panel: **Your best and worst trips**. A trip starts when you buy or sell, and ends when you hold nothing again.\n\nPress **Show me** beside a bad one to mark it on the chart, and look at what the price was doing. That's how traders review their day, and it's often the quickest way to an idea for better code." },
  { id: "windows", when: (info) => info.windows_open && info.game.tools.some((tool) => tool.installed), title: "You can try every window at once",
    text: "At the bottom of this page, there's a new panel: **Which window is best?** It trades your setup with eleven different windows and draws what each one made.\n\nIt does that twice, on two sets of markets. The one that wins on the first set doesn't always win on the second, and seeing how far it drops tells you how much of its lead was luck." },
  { id: "deals", when: (info) => info.deals_open, title: "Somebody has a side deal for you",
    text: "There's a new page called **Side deals**, with small puzzles about money, such as naming one price for sixty secretive farmers. You play them by hand first. Then you write a function that answers any version of them, for credits.\n\nMore of them open as you finish topics in Training." },
  { id: "two-exchanges", when: (info) => info.game.parts.some((part) => part.id === "scanner" && part.installed), title: "Your desk reaches a second exchange",
    text: "There's a new page called **Two exchanges**. Your gap scanner watches the same stock in two places and points out every moment when you could buy in one and sell for more in the other.\n\nThe catch is that your orders need a few ms to get there. Some gaps are gone by then, and that can cost you money." },
  { id: "limit", when: (info) => info.game.owned.includes("limit"), title: "Your desk can hold up to 10 shares",
    text: "`decide` may now return any number from -10 to 10.\n\nA large order has a new problem: only a few shares are waiting at the best price. Once they're gone, the rest of your order gets the next price, which is worse. In the list of trades, one order can now show up as several." },
  { id: "book", when: (info) => info.game.owned.includes("book"), title: "You can see the order book",
    text: "The book shows how many shares other traders want to buy and sell, and at which prices. The three best prices on each side are now beside the chart.\n\nOften, though not always, more shares wait on the side the price is about to move away from. Your strategy can read the book too: add an input called `book` to `decide`. The strategy tab lists everything it can ask for." },
  { id: "names", when: (info) => info.game.owned.includes("names"), title: "You can see who else is trading",
    text: "Most people trade through a broker, and every trade now shows which one. Each broker's customers have habits, and those stay the same from day to day. Some may know something you don't.\n\nPick a broker beside **Other people's trades** to see its trades on the chart. Watch a few markets, and then decide whether anybody is worth following. To use it in code, add an input called `trades` to `decide`." },
  { id: "wire", when: (info) => info.game.owned.includes("wire"), title: "Your newswire is on",
    text: "On news days, a headline comes out just before the price jumps for good. Add an input called `news` to `decide`. It's `\"up\"` or `\"down\"` for a short while after a headline, and `None` the rest of the time." },
  { id: "twins", when: (info) => info.game.owned.includes("twins"), title: "You can trade a pair",
    text: "KOA and KOB are two companies in the same business, so their prices rise and fall together. **DUO** is the gap between them. When you buy one DUO, the desk buys a KOA and sells a KOB.\n\nThat way, it hardly matters where the whole market goes. You only care whether the two have drifted apart. The gap moves slowly, so a longer window may suit it. It can also stay wide for a while, and sometimes news changes it for good." },
  { id: "risk", when: (info) => info.game.parts.some((part) => part.id === "risk" && part.installed), title: "Your risk guard is on duty",
    text: "Choose how much the desk may lose in a day, next to the Play button. When the loss gets that far, your guard sells everything and keeps the desk out of the market until the close. It saves you on terrible days. On some others, it stops you just before things get better." },
  { id: "cluster", when: (info) => info.game.owned.includes("cluster"), title: "Your test cluster is running",
    text: "At the bottom of this page, your setup is now tested on 100 other markets. With more markets, luck cancels out, so even a small improvement shows." },
];

export function introCard(info) {
  const intro = INTROS.find((item) => !info.seen.includes(item.id) && item.when(info));
  if (!intro) return null;
  const card = el("section", { class: "card intro" }, icon("hint"),
    el("div", {}, el("h2", {}, intro.title), ...intro.text.split("\n\n").map((part) => el("p", {}, label(part)))),
    el("button", { onclick: async () => {
      info.seen = (await api("/api/desk/seen", { name: intro.id })).seen;
      const next = introCard(info);
      if (next) card.replaceWith(next); else card.remove();
    } }, "Got it"));
  return card;
}
