import { api, el, icon, ring, markdown, label, codeBlock, tag, toast, LEVELS } from "./ui.js";
import { refreshStanding } from "./main.js";
import { codeStep } from "./code.js";
import { levelName, proofCard, stageList } from "./mastery.js";
import { onwardCard } from "./path.js";

const KIND = { lesson: "Read", resources: "Watch and read", quiz: "Quiz", code: "Code" };

export async function showUnit(page, unitId, stepId) {
  const unit = await api(`/api/unit/${encodeURIComponent(unitId)}`);
  const step = [...unit.steps, ...unit.variations].find((item) => item.id === stepId)
    || unit.steps.find((item) => item.id === unit.next) || unit.steps[0];
  // After a variation, carry on from the problem it belongs to.
  const position = unit.steps.findIndex((item) => item.id === (step.of || step.id));
  const following = unit.steps[position + 1];

  const goNext = () => {
    location.hash = following ? `#/unit/${unit.id}/${following.id}` : `#/map/${unit.id}`;
  };
  const context = {
    unit, step, following, goNext,
    // Redraw the step list after something was finished, without losing the page.
    refresh: async () => {
      const latest = await api(`/api/unit/${unit.id}`);
      const seen = page.querySelector(".steps ol")?.scrollTop;
      const list = stepList(latest, step);
      page.querySelector(".steps")?.replaceWith(list);
      if (seen) page.querySelector(".steps ol").scrollTop = seen;
      const game = await refreshStanding();
      if (latest.complete) offerNext(list, game, unit.id);
      return latest;
    },
  };

  page.className = step.type === "code" ? "unit-page coding" : "unit-page";
  const body = el("section", { class: "step" });
  page.replaceChildren(stepList(unit, step), body);
  showCurrent(page.querySelector(".steps ol"));
  const list = page.querySelector(".steps");
  if (unit.complete) api("/api/game").then((game) => offerNext(list, game, unit.id), () => {});
  if (step.type === "code") return codeStep(body, context);
  body.append(el("header", { class: "step-head" },
    el("h1", {}, step.title),
    el("div", { class: "row tags" }, tag(KIND[step.type], step.type === "quiz" ? "orange" : "blue"), step.minutes && tag(`${step.minutes} min`))));
  if (step.type === "lesson") lessonStep(body, context);
  else if (step.type === "resources") resourceStep(body, context);
  else quizStep(body, context);
  return null;
}

function offerNext(list, game, unitId) {
  const card = onwardCard(game, unitId);
  if (!card || list.querySelector(".onward")) return;
  list.querySelector(".back").after(card);
  showCurrent(list.querySelector("ol"));      // the card takes some of its room
}

function stepRow(unit, step, current) {
  const { state } = step;
  const kind = step.of ? "Variation" : step.type === "code" ? LEVELS[step.difficulty][0] : KIND[step.type];
  const progress = state.done ? (step.type === "code" ? levelName(state.mastery).toLowerCase() : "done") : state.blocked_by ? "locked" : "";
  const note = [kind, step.optional && "optional", state.speed && "fast", progress].filter(Boolean).join(", ");
  return el("li", { class: step.of ? "variation" : null },
    el("a", { href: `#/unit/${unit.id}/${step.id}`, "aria-current": step.id === current.id ? "step" : null },
      state.blocked_by && !state.done ? icon("lock") : ring(state.done ? 1 : 0),
      el("span", {}, step.title, el("small", {}, note))));
}

// On a coding page the list has its own scrollbar, so start at the step that's open.
function showCurrent(list) {
  const row = list.querySelector("[aria-current]")?.getBoundingClientRect();
  if (row) list.scrollTop += row.top - list.getBoundingClientRect().top - (list.clientHeight - row.height) / 2;
}

function stepList(unit, current) {
  // Variations stay out of the list until one is needed, started or open now.
  const extra = (step) => unit.variations.filter((item) => item.of === step.id
    && (step.state.mastery?.level === "variation" || item.state.tries > 0 || item.id === current.id));
  const share = unit.finished / Math.max(1, unit.needed);
  return el("nav", { class: "steps", "aria-label": "Steps in this topic" },
    el("a", { class: "back", href: `#/map/${unit.id}` }, icon("back"), "Training"),
    el("div", { class: "card" }, el("h2", {}, unit.title), el("p", { class: "quiet" }, unit.goal)),
    el("div", { class: "card flush" },
      el("div", { class: "card-head" }, ring(share), el("b", {}, `${Math.round(share * 100)}%`), el("span", { class: "quiet" }, `${unit.finished} of ${unit.needed}`)),
      el("ol", {}, unit.steps.flatMap((step) => [step, ...extra(step)]).map((step) => stepRow(unit, step, current)))),
    el("div", { class: "card" }, stageList(unit.stages), proofCard(unit)));
}

function footer(context, finishLabel, finish) {
  return el("footer", { class: "step-foot" },
    el("button", { class: "primary", onclick: async (event) => {
      event.target.disabled = true;
      try { await finish(); context.goNext(); } catch (error) { event.target.disabled = false; toast(error.message); }
    } }, finishLabel),
    context.following && el("span", { class: "quiet" }, `Next: ${context.following.title}`));
}

// ---------- lesson ----------

function lessonStep(body, context) {
  const { unit, step } = context;
  for (const block of step.blocks) {
    if (block.md !== undefined) body.append(markdown(block.md));
    if (block.visual) body.append(arrayVisual(block.visual));
  }
  body.append(footer(context, step.state.done ? "Next step" : "Got it, next step", async () => {
    if (!step.state.done) await api(`/api/unit/${unit.id}/${step.id}/done`, {});
    refreshStanding();
  }));
}

function arrayVisual(visual) {
  let at = 0;
  let timer = null;
  const cells = el("div", { class: "cells" });
  const facts = el("div", { class: "facts" });
  const caption = el("p", { class: "caption", "aria-live": "polite" });
  const count = el("span", { class: "quiet" });
  const back = el("button", { onclick: () => { stop(); move(-1); } }, "Back");
  const forward = el("button", { class: "primary", onclick: () => { stop(); move(1); } }, "Next");
  const auto = el("button", { onclick: () => {
    if (timer) { stop(); return; }
    if (at === visual.frames.length - 1) at = -1;
    auto.textContent = "Pause";
    move(1);
    timer = setInterval(() => { if (!document.contains(cells)) stop(); else move(1); }, 1600);
  } }, "Play");

  function stop() { clearInterval(timer); timer = null; auto.textContent = "Play"; }
  function move(by) {
    at = Math.max(0, Math.min(visual.frames.length - 1, at + by));
    draw();
    if (at === visual.frames.length - 1) stop();
  }
  function draw() {
    const frame = visual.frames[at];
    const pointers = Object.entries(frame.pointers || {});
    cells.replaceChildren(...visual.values.map((value, index) => {
      const marks = ["active", "enter", "leave"].filter((name) => (frame[name] || []).includes(index));
      const names = pointers.filter(([, spot]) => spot === index).map(([name]) => name);
      // Words as well as colour, so the picture works without seeing the colours.
      const word = marks.includes("enter") ? "in" : marks.includes("leave") ? "out" : "";
      return el("div", { class: `cell ${marks.join(" ")}` },
        el("small", {}, word), el("b", {}, String(value)), el("small", {}, String(index)),
        el("small", { class: "pointer" }, names.length ? `▲ ${names.join(", ")}` : ""));
    }));
    facts.replaceChildren(...Object.entries(frame.vars || {}).map(([name, value]) =>
      el("span", {}, `${name} = `, el("b", {}, typeof value === "string" ? value : JSON.stringify(value)))));
    caption.replaceChildren(label(frame.caption));
    count.textContent = `${at + 1} of ${visual.frames.length}`;
    back.disabled = at === 0;
    forward.disabled = at === visual.frames.length - 1;
  }
  draw();
  return el("figure", { class: "visual" }, visual.title && el("figcaption", {}, visual.title),
    el("div", { class: "cells-scroll" }, cells), facts, caption, el("div", { class: "row" }, back, forward, auto, count));
}

// ---------- resources ----------

function youtube(item) {
  const url = new URL(item.url);
  const id = url.hostname === "youtu.be" ? url.pathname.slice(1)
    : /(^|\.)youtube\.com$/.test(url.hostname) ? url.searchParams.get("v") : null;
  if (!id || !/^[\w-]{6,20}$/.test(id)) return null;
  const seconds = (text) => text.split(":").reduce((total, part) => total * 60 + Number(part), 0);
  const times = (item.section || "").match(/^(\d+(?::\d+)+)\s*[-–]\s*(\d+(?::\d+)+)/);
  const from = times ? seconds(times[1]) : parseInt(url.searchParams.get("t") || "0", 10) || 0;
  const range = `&start=${from}${times ? `&end=${seconds(times[2])}` : ""}`;
  return `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0${range}`;
}

function resourceStep(body, context) {
  const { unit, step } = context;
  body.append(el("p", { class: "quiet" }, "Videos and links need an internet connection. Everything else here works offline."));
  step.items.forEach((item, index) => {
    const embed = youtube(item);
    const seen = el("input", { type: "checkbox", checked: step.seen.includes(index), onchange: () =>
      api(`/api/unit/${unit.id}/${step.id}/seen`, { item: index, seen: seen.checked }).catch((error) => toast(error.message)) });
    const card = el("article", { class: "resource" },
      el("div", { class: "resource-text" },
        el("div", { class: "row tags" }, tag({ video: "Video", docs: "Documentation", article: "Article" }[item.kind], item.kind === "video" ? "red" : ""),
          el("span", { class: "quiet" }, [item.by, item.minutes && `${item.minutes} min`, item.optional && "optional"].filter(Boolean).join(", "))),
        el("h2", {}, item.title),
        item.why && el("p", {}, label(item.why)),
        item.section && el("p", { class: "quiet" }, `Section: ${item.section}`)),
      el("div", { class: "row" },
        embed && el("button", { class: "primary", onclick: (event) => {
          card.append(el("iframe", { src: embed, title: item.title, allow: "autoplay; encrypted-media; picture-in-picture; fullscreen",
            allowfullscreen: true, referrerpolicy: "strict-origin-when-cross-origin" }));
          event.target.remove();
        } }, "Play here"),
        el("a", { class: "button", href: item.url, target: "_blank", rel: "noopener" }, embed ? "Open on YouTube" : "Open"),
        el("label", { class: "check" }, seen, "Done")));
    body.append(card);
  });
  body.append(footer(context, step.state.done ? "Next step" : "I've seen enough, next step", async () => {
    if (!step.state.done) await api(`/api/unit/${unit.id}/${step.id}/done`, {});
    refreshStanding();
  }));
}

// ---------- quiz ----------

function quizStep(body, context) {
  const { unit, step } = context;
  const answers = { ...step.state.answers };
  let at = Math.max(0, step.questions.findIndex((question) => !answers[question.id]?.settled));
  const card = el("div", { class: "quiz" });
  body.append(card);

  function draw() {
    const question = step.questions[at];
    const settled = answers[question.id]?.settled;
    let picked = null;
    const result = el("div", { "aria-live": "polite" });
    const options = question.options.map((option, index) => el("button", {
      class: `option ${settled && index === question.answer ? "right" : ""}`, disabled: settled,
      "aria-pressed": "false", onclick: () => {
        picked = index;
        options.forEach((other, spot) => other.setAttribute("aria-pressed", spot === index));
        check.disabled = false;
      },
    }, label(option)));
    const check = el("button", { class: "primary", disabled: true, onclick: () => send({ choice: picked }) }, "Check");
    const reveal = el("button", { class: "quiet-button", hidden: !(answers[question.id]?.tries >= 2) || settled, onclick: () => send({ reveal: true }) }, "Show the answer ", tag("−5 XP", "red"));

    async function send(choice) {
      check.disabled = true;
      let reply;
      try {
        reply = await api(`/api/unit/${unit.id}/${step.id}/answer`, { question: question.id, ...choice });
      } catch (error) { toast(error.message); check.disabled = false; return; }
      answers[question.id] = reply.record;
      if (reply.record.settled) {
        Object.assign(question, { answer: reply.answer, explain: reply.explain });
        draw();
        await context.refresh();
        return;
      }
      options[choice.choice].classList.add("wrong");
      options[choice.choice].disabled = true;
      result.replaceChildren(el("p", { class: "warn" }, "✕ Not that one. Have another go."));
      reveal.hidden = reply.record.tries < 2;
    }

    if (settled) {
      const record = answers[question.id];
      result.append(el("p", { class: record.correct ? "good" : "warn" },
        record.correct ? (record.tries === 1 ? "✓ Right first time, +10 XP" : "✓ Right, +4 XP") : "Answer shown"), markdown(question.explain));
    }
    const last = at === step.questions.length - 1;
    const finished = step.questions.every((item) => answers[item.id]?.settled);
    card.replaceChildren(
      el("div", { class: "dots", role: "group", "aria-label": "Questions" }, step.questions.map((item, index) => {
        const record = answers[item.id];
        return el("button", { class: `dot ${record?.settled ? (record.correct ? "right" : "shown") : ""}`,
          "aria-current": index === at ? "true" : null, onclick: () => { at = index; draw(); } }, String(index + 1));
      })),
      markdown(question.prompt), question.code ? codeBlock(question.code, question.language) : "",
      el("div", { class: "options" }, options), result,
      el("div", { class: "row" },
        settled
          ? el("button", { class: "primary", onclick: () => {
            if (!last) { at += 1; draw(); } else if (finished) context.goNext();
            else { at = step.questions.findIndex((item) => !answers[item.id]?.settled); draw(); }
          } }, !last ? "Next question" : finished ? `Next: ${context.following?.title || "back to the map"}` : "Go to the unanswered question")
          : check,
        reveal,
        el("span", { class: "quiet" }, `Question ${at + 1} of ${step.questions.length}`)));
  }
  draw();
}
