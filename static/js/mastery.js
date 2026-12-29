// How a problem's mastery and reviews are worded, wherever they appear.

import { el, icon, plural, tag } from "./ui.js";

const LEVEL = {
  new: ["Not tried yet", ""], trying: ["Not solved yet", "orange"], helped: ["Solved with hints", "yellow"],
  variation: ["Needs a variation", "yellow"], solved: ["Solved alone", "blue"], mastered: ["Mastered", "green"],
};
export const levelName = (state) => LEVEL[state.level][0];
export const levelTag = (state) => tag(...LEVEL[state.level]);

const dayNumber = (day) => Date.parse(`${day}T00:00:00Z`) / 86_400_000;
export const daysUntil = (day, today) => Math.round(dayNumber(day) - dayNumber(today));
export function when(day, today) {
  const days = daysUntil(day, today);
  if (days <= 0) return "today";
  return days === 1 ? "tomorrow" : `in ${days} days`;
}

export const solved = (state) => !["new", "trying"].includes(state.level);

// Filled dots for the reviews passed so far, out of five.
export const reviewDots = (state) => el("span", { class: "review-dots", role: "img", "aria-label": `${state.reviews} of ${state.of} reviews passed` },
  Array.from({ length: state.of }, (_, index) => el("i", { class: index < state.reviews ? "on" : null })));

const TO_GO = {
  helped: "Solve it without hints to count it as solved alone.",
  solved: "Solve it alone on one more day to master it.",
  mastered: "You've solved it alone on separate days.",
};

// What is left to do on one solved problem, and when it comes back.
export function progressCard(state, today, variations, unitId) {
  if (!solved(state)) return "";
  const waiting = variations.find((item) => !item.state.done) || variations[0];
  const need = state.level !== "variation" ? TO_GO[state.level]
    : waiting ? "You saw the solution, so solve a variation without help to clear this."
      : "You saw the solution, so this needs a variation solved without help. None has been written for it yet.";
  return el("div", { class: "card mastery" },
    el("div", { class: "row" }, levelTag(state), reviewDots(state),
      el("span", { class: "quiet" }, state.due ? `Review ${state.reviews + 1} of ${state.of} is ${daysUntil(state.due, today) <= 0 ? "due today" : when(state.due, today)}` : "Every review passed")),
    el("p", {}, need),
    waiting ? el("a", { class: "button", href: `#/unit/${unitId}/${waiting.id}` }, `Try a variation: ${waiting.title}`) : "");
}

// The list of problems to come back to, for the Training page.
export function dueCard({ due, next_day: nextDay, next_count: nextCount }, today) {
  const row = (item) => {
    const target = item.level === "variation" && item.variation ? item.variation : item.step;
    const why = item.level === "variation" ? "Needs a variation" : `Review ${item.reviews + 1} of ${item.of}`;
    return el("li", {}, el("a", { href: `#/unit/${item.unit}/${target}` }, item.title), el("small", {}, `${why}. ${item.topic}`));
  };
  const later = nextDay ? `${plural(nextCount, "problem")} ${nextCount === 1 ? "comes" : "come"} back ${when(nextDay, today)}.` : "";
  return el("section", { class: "card due" },
    el("div", { class: "row" }, el("h2", {}, "Due today"), due.length ? tag(String(due.length), "blue") : ""),
    due.length ? el("ul", {}, due.slice(0, 4).map(row)) : el("p", { class: "quiet" }, later ? `Nothing to review. ${later}` : "Problems you solve come back here after 1, 3, 7, 14 and 30 days."),
    due.length > 4 ? el("details", {}, el("summary", {}, `${due.length - 4} more`), el("ul", {}, due.slice(4).map(row))) : "",
    due.length && later ? el("p", { class: "quiet" }, `Then ${later}`) : "");
}

export const STAGE = {
  theory: "Theory", guided: "Guided", independent: "Independent",
  interview: "Interview", optimise: "Optimise", production: "Production",
};
export const stageList = (stages) => el("ul", { class: "stages" }, stages.map(({ id, done, total }) =>
  el("li", { class: done === total ? "done" : null }, el("span", {}, STAGE[id]),
    el("span", { class: "bar" }, el("i", { style: `width:${Math.round((100 * done) / total)}%` })), el("span", {}, `${done}/${total}`))));

// Lets the player skip a topic they already know by solving a few of its problems.
export function proofCard({ id, proof, proven, complete }) {
  if (!proof.length || (complete && !proven)) return "";
  if (proven) return el("p", { class: "good" }, "✓ Proven. The rest of this topic is optional.");
  return el("div", { class: "proof" }, el("h3", {}, "Know this already?"),
    el("p", { class: "quiet" }, `Solve ${proof.length === 1 ? "this" : `these ${proof.length}`} without hints and the topic is done.`),
    el("ul", {}, proof.map((item) => el("li", {}, icon(item.alone ? "check" : "next"),
      el("a", { href: `#/unit/${id}/${item.id}` }, item.title)))));
}
