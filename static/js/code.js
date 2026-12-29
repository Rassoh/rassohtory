import { api, el, icon, markdown, label, codeBlock, dataTable, plural, tag, toast, shortcut, LEVELS, REOPEN } from "./ui.js";
import { refreshStanding } from "./main.js";
import { STAGE, levelName, progressCard, solved, when } from "./mastery.js";
import { autosave, makeEditor, swapIn, tabbed, unsaved, versionList } from "./editor.js";

const TITLES = {
  syntax_error: "Python couldn't read your code", missing_function: "Your function or class is missing",
  runtime_error: "Your code raised an error", pending: "Not written yet",
  timeout: "Your code ran out of time", crashed: "Your code stopped without an answer",
  missing_file: "The saved file is missing", sql_error: "SQLite couldn't run your query",
};
const EVENTS = { run: "Ran the sample tests", submit: "Submitted", speed: "Speed trial", replaced: "Kept before a change" };

// Worked solutions, simplest first.
export const approachList = (approaches, language) => approaches.map((item, index) => el("section", { class: "approach" },
  el("h2", {}, `${index + 1}. ${item.title}`),
  item.speed === null ? "" : el("div", { class: "row tags" }, item.speed ? tag("Passes the speed trial", "green") : tag("Too slow for the speed trial", "yellow")),
  el("h3", {}, "Intuition"), markdown(item.intuition),
  el("h3", {}, "Steps"), el("ol", {}, item.steps.map((line) => el("li", {}, label(line)))),
  el("h3", {}, "Code"), codeBlock(item.code, language),
  el("h3", {}, "Time and space"),
  el("dl", {}, el("dt", {}, "Time"), el("dd", {}, label(item.time)), el("dt", {}, "Space"), el("dd", {}, label(item.space)))));

export async function codeStep(body, context) {
  const { unit, step } = context;
  const base = `/api/code/${unit.id}/${step.id}`;
  const sql = step.language === "sql";
  if (sql && !step.sample) throw new Error(REOPEN);
  const key = `${unit.id}/${step.id}`;
  let loaded = await api(base);
  // A problem solved on an earlier day starts blank again. Unsaved typing goes in first.
  if (loaded.due && unsaved(key) === null) loaded = await api(`${base}/blank`, {});
  let history = loaded.history;
  let fresh = loaded.fresh;     // solved before, and being tried again from blank
  let busy = false;
  let passed = step.state.done;
  let mastery = step.state.mastery;
  const drawsLine = ["average", "weighted"].includes(step.desk);   // only a line's speed changes the Desk's delay
  const varied = () => context.unit.variations.filter((item) => item.of === step.id);
  async function refresh() {
    context.unit = await context.refresh();
    mastery = [...context.unit.steps, ...context.unit.variations].find((item) => item.id === step.id)?.state.mastery || mastery;
    drawMastery();
  }

  // ----- left: the task -----

  const task = el("div", { class: "tab-body" });
  const standing = el("div", {});
  const parent = context.unit.steps.find((item) => item.id === step.of);
  function drawMastery() {
    standing.hidden = !solved(mastery) || Boolean(step.of);
    if (!standing.hidden) standing.replaceChildren(progressCard(mastery, context.unit.today, varied(), unit.id));
  }
  function drawTask(extra = {}) {
    const followups = extra.followups || step.followups;
    const related = extra.related || step.related;
    task.replaceChildren(
      el("h1", {}, step.title),
      el("div", { class: "row tags" }, tag(...LEVELS[step.difficulty]), step.desk ? tag("Powers the Desk", "pink")
        : ["interview", "optimise", "production"].includes(step.stage) && tag(STAGE[step.stage]),
        step.optional && tag("Optional"), step.minutes && tag(`${step.minutes} min`)),
      parent ? el("p", { class: "quiet" }, "A variation of ", el("a", { href: `#/unit/${unit.id}/${parent.id}` }, parent.title), ". Solve it without hints and it counts as a review of that problem.") : "",
      standing,
      markdown(step.prompt),
      ...(step.examples || []).map((example, index) => el("div", { class: "example" },
        el("h3", {}, `Example ${index + 1}`),
        el("dl", {}, el("dt", {}, "Input"), el("dd", {}, codeBlock(example.input)),
          el("dt", {}, "Output"), el("dd", {}, codeBlock(example.output))),
        example.note ? markdown(example.note) : "")),
      ...(sql ? sampleTables(step) : []),
      ...(step.constraints?.length ? [el("h3", {}, "Rules"), el("ul", {}, step.constraints.map((rule) => el("li", {}, label(rule))))] : []),
      ...(followups?.length ? [el("h3", {}, "Interview follow-up"), el("p", { class: "quiet" }, "Answer out loud or in the project chat."),
        el("ul", {}, followups.map((item) => el("li", {}, label(item))))] : []),
      ...(related?.length ? [el("h3", {}, "Same skill elsewhere"), el("ul", {}, related.map((item) =>
        el("li", {}, el("a", { href: item.url, target: "_blank", rel: "noopener" }, item.title))))] : []));
  }
  drawTask();
  drawMastery();

  const versions = el("div", { class: "tab-body" });
  const describe = (entry) => el("span", {}, EVENTS[entry.event] || entry.event,
    entry.total !== undefined && el("span", { class: entry.passing === entry.total && entry.status === "ok" ? "good" : "warn" },
      entry.status === "ok" || entry.passing ? ` ${entry.passing} of ${entry.total}` : ` ${(TITLES[entry.status] || entry.status).toLowerCase()}`));
  function drawVersions() {
    const older = new Set(history.filter((entry) => entry.shut).map((entry) => entry.version)).size;
    versions.replaceChildren(...versionList(history.filter((entry) => !entry.shut), describe, async (version) => {
      try {
        await swapIn(editor, keeper, version, `${base}/version/${version}`);
        history = (await api(base)).history;
        drawVersions();
      } catch (error) { toast(error.message); }
    }), older ? el("p", { class: "quiet" }, icon("lock"), ` ${plural(older, "version")} from earlier days ${older === 1 ? "is safe. It opens" : "are safe. They open"} again when you pass, or when you peek under Solutions.`) : "");
  }

  const hints = el("div", { class: "tab-body" });
  async function drawHints(view) {
    try { view ||= await api(`${base}/hints`); } catch (error) { hints.replaceChildren(el("p", { class: "warn" }, error.message)); return; }
    const number = view.given.length + 1;
    const buy = view.cost !== null && el("button", { disabled: view.waiting, onclick: async (event) => {
      event.currentTarget.disabled = true;
      try { await drawHints(await api(`${base}/hints`, { number })); await refreshStanding(); } catch (error) { toast(error.message); drawHints(); }
    } }, icon("hint"), `Show hint ${number}`, tag(`−${view.cost} XP`, "red"));
    hints.replaceChildren(
      el("p", { class: "quiet" }, view.total
        ? view.free ? "You've solved this one, so every hint is open."
          : `Hints start with a question and get more specific. None of them gives you the code.${view.given.length ? "" : " Using one means you solve it with help, so you'll need another go alone to master it."}`
        : "There are no hints for this problem yet. Ask Claude in the project chat."),
      ...view.given.map((hint, index) => el("div", { class: "card" }, el("h3", {}, `Hint ${index + 1}`), markdown(hint))),
      buy || "",
      view.waiting ? el("p", { class: "quiet" }, "Try the last hint first. The next one opens after you run or submit again.") : "",
      view.total && view.cost === null && !view.free ? el("p", { class: "quiet" }, "That's every hint. If you're still stuck, ask Claude in the project chat.") : "");
  }

  const solutions = el("div", { class: "tab-body" });
  async function drawSolutions(view) {
    try { view ||= await api(`${base}/solutions`); } catch (error) { solutions.replaceChildren(el("p", { class: "warn" }, error.message)); return; }
    solutions.replaceChildren(...(view.open ? openSolutions(view) : [shutSolutions(view)]));
  }

  function shutSolutions(view) {
    if (!view.fresh) {
      return el("div", { class: "card" }, el("h3", {}, icon("lock"), " Solutions open when you pass"),
        el("p", {}, "Submit code that passes every test. Then the worked solutions and all the hints are free for the rest of the day."));
    }
    const peek = el("button", { onclick: async () => {
      peek.disabled = true;
      try {
        const reply = await api(`${base}/peek`, {});
        fresh = false;
        history = reply.history;
        drawSolutions(reply);
        results.replaceChildren(el("p", {}, "Everything is open for today. Passing now is practice, and the problem comes back blank tomorrow."));
        await refresh();
      } catch (error) { toast(error.message); drawSolutions(); }
    } }, icon("book"), "Peek", tag(`−${view.cost} XP`, "red"));
    return el("div", { class: "card" }, el("h3", {}, icon("lock"), " You've solved this before"),
      el("p", {}, "Pass it again and everything here opens for free. Or pay to see your old code, the solutions and the hints for the rest of the day."),
      step.of ? "" : el("p", { class: "quiet" }, "After a peek, this problem needs a variation solved without help before it counts as mastered."),
      loaded.bonus ? el("p", { class: "quiet" }, `If you peek, passing today won't earn the +${loaded.bonus} XP for solving it again. You can still earn that on another day.`) : "",
      el("div", { class: "row" }, peek));
  }

  function openSolutions({ yours, approaches }) {
    const sections = approachList(approaches, step.language);
    return [
      el("p", { class: "quiet" }, "Open for today. Next time you come back on another day, this problem starts blank again."),
      sections.length > 1 && el("div", { class: "row jump" }, approaches.map((item, index) =>
        el("button", { onclick: () => sections[index].scrollIntoView({ behavior: "smooth", block: "start" }) }, `${index + 1}. ${item.title}`))),
      yours && el("details", { class: "case", open: true }, el("summary", {}, `Your passing code, version ${yours.version}`), codeBlock(yours.code, step.language)),
      ...sections,
      !sections.length && el("p", {}, "No worked solution has been written for this one yet. You can ask for one in the project chat."),
    ].filter(Boolean);
  }

  const tabs = tabbed([
    { name: "Task", symbol: "task", panel: task },
    { name: "Hints", symbol: "hint", panel: hints, onshow: () => drawHints() },
    { name: "Solutions", symbol: "book", panel: solutions, onshow: () => drawSolutions() },
    { name: "Versions", symbol: "versions", panel: versions, onshow: drawVersions },
  ]);

  // ----- right: editor and results -----

  const status = el("span", { class: "quiet" }, "Saved");
  const run = el("button", { class: "go", onclick: () => execute("run") }, "Run tests");
  const submit = el("button", { class: "primary", onclick: () => execute("submit") }, "Submit");
  const blank = el("button", { class: "quiet-button", onclick: startBlank }, passed ? "Solve again from blank" : "Start over");
  const results = el("div", { class: "results", "aria-live": "polite" });
  const holder = el("div", { class: "editor" });
  const locked = step.state.blocked_by;

  body.replaceChildren(
    el("div", { class: "pane" }, tabs.bar, task, hints, solutions, versions),
    el("div", { class: "pane work" },
      el("div", { class: "toolbar" }, el("code", {}, sql ? "SQL query" : step.entry.name), status, blank),
      holder,
      el("div", { class: "toolbar" }, el("span", { class: "quiet" }, `${shortcut("'")} runs the samples, ${shortcut("Return")} submits`), run, submit),
      results));

  const editor = makeEditor(holder, unsaved(key) ?? loaded.code, {
    run: () => execute("run"), submit: () => execute("submit"), leaveTo: () => run,
    name: sql ? "SQL editor" : "Python editor", language: step.language,
  });
  const keeper = autosave(editor, { key, path: `${base}/draft`, saved: loaded.saved, starter: loaded.starter, status });
  if (locked) {
    results.replaceChildren(el("p", {}, `Pass “${locked}” to submit this one. You can read it and start writing now.`));
    submit.disabled = true;
  } else {
    results.replaceChildren(...(fresh ? freshStart() : [el("p", { class: "quiet" }, passed
      ? "You've passed this one. Improve it, compare it under Solutions, or solve it again from blank."
      : "Run tests tries the samples. Submit runs every test.")]));
  }

  function freshStart() {
    return [el("h2", {}, "A fresh try"),
      el("p", {}, `You've solved this before, so it's blank again for practice. ${loaded.bonus ? `Pass it for +${loaded.bonus} XP, and the` : "Pass it and the"} hints and solutions open for the day.`),
      el("p", { class: "quiet" }, `Your XP and old code are safe${step.desk ? ", and the Desk still runs your last passing version" : ""}.`)];
  }

  // ----- running -----

  function setBusy(on, name) {
    busy = on;
    run.disabled = on;
    submit.disabled = on || Boolean(locked);
    blank.disabled = on;
    if (on) results.replaceChildren(el("p", { class: "quiet" }, name));
  }

  async function execute(kind) {
    if (busy || (kind === "submit" && locked)) return;
    setBusy(true, kind === "run" ? "Running the sample tests…" : "Running every test…");
    await keeper.save();
    try {
      const code = editor.getValue();
      const reply = await api(`${base}/${kind}`, { code, based_on: keeper.saved });
      keeper.saved = code;
      history = reply.history;
      showResult(reply.result, kind);
      if (kind === "submit" && reply.result.passed) await celebrate(reply);
      else if (kind === "submit") refresh();
      if (!versions.hidden) drawVersions();
      if (!hints.hidden) drawHints();
      if (kind === "submit" && !solutions.hidden) drawSolutions();
    } catch (error) {
      results.replaceChildren(el("p", { class: "warn" }, error.message));
    }
    setBusy(false);
  }

  function showResult(result, kind) {
    const broken = result.status !== "ok" ? result : null;
    const bad = result.results.filter((item) => item.status !== "passed");
    editor.markLine(broken?.line || bad.find((item) => item.line)?.line);
    const parts = [el("h2", { class: result.passed ? "good" : "warn" },
      result.passed ? `✓ ${plural(result.total, "test")} passed` : broken && !result.results.length
        ? `✕ ${TITLES[broken.status] || "Something went wrong"}` : `✕ ${result.passing} of ${result.total} tests passed`)];
    if (broken) {
      parts.push(el("p", {}, broken.results.length ? `${TITLES[broken.status] || ""}. ${broken.message}` : broken.message,
        broken.line ? ` Line ${broken.line}.` : ""));
    }
    if (result.printed) parts.push(printed(result.printed, "Printed while your code loaded"));
    // On a submit, show the first failure only: one small case to think about.
    const shown = kind === "submit" ? bad.slice(0, 1) : result.results;
    parts.push(...shown.filter((item) => item.status !== "pending").map(caseCard));
    if (kind === "submit" && bad.length > 1) parts.push(el("p", { class: "quiet" }, `${plural(bad.length - 1, "more test")} didn't pass. Start with this one.`));
    if (!result.passed && kind === "submit") parts.push(el("p", { class: "quiet" }, step.hint_count ? "Stuck? Open Hints beside the task." : "Stuck? Ask Claude in the project chat."));
    if (kind === "run" && result.passed) parts.push(el("p", { class: "quiet" }, `Submit to run all ${step.test_count} tests.`));
    results.replaceChildren(...parts);
  }

  const printed = (text, title) => el("details", { open: true }, el("summary", {}, title), el("pre", {}, text));

  function caseCard(item) {
    if (item.tables) return queryCard(item);
    const rows = [["Input", item.call]];
    if (item.expected !== undefined) rows.push(["Expected", item.expected], ["Yours", item.actual]);
    if (item.status === "error") rows.push(["Error", `${item.message}${item.line ? `\nLine ${item.line}` : ""}`]);
    if (item.status === "timeout") rows.push(["Stopped", `Ran out of time${item.line ? ` at line ${item.line}` : ""}`]);
    return el("details", { class: "case", open: item.status !== "passed" },
      el("summary", {}, el("span", { class: item.status === "passed" ? "good" : "warn" }, item.status === "passed" ? "✓ " : "✕ "), item.name),
      item.status === "failed" && item.message ? el("p", {}, item.message) : "",
      el("dl", {}, rows.flatMap(([name, value]) => [el("dt", {}, name), el("dd", {}, el("pre", {}, value))])),
      item.printed ? printed(item.printed, "Printed") : "");
  }

  function queryCard(item) {
    return el("details", { class: "case", open: item.status !== "passed" },
      el("summary", {}, el("span", { class: item.status === "passed" ? "good" : "warn" }, item.status === "passed" ? "✓ " : "✕ "), item.name),
      el("div", { class: "query" },
        item.message ? el("p", {}, item.message) : null,
        item.actual ? el("div", { class: "tables" },
          el("div", {}, el("h3", {}, item.ordered ? "Expected, in this order" : "Expected, in any order"), dataTable(item.expected)),
          el("div", {}, el("h3", {}, "Yours"), dataTable(item.actual))) : el("p", {}, "Ran out of time."),
        el("h3", {}, item.tables.length > 1 ? "From these tables" : "From this table"),
        el("div", { class: "tables" }, item.tables.map((table) => dataTable(table)))));
  }

  async function celebrate(reply) {
    const first = !passed;
    const again = fresh;
    passed = true;
    fresh = false;
    blank.textContent = "Solve again from blank";
    const lines = [];
    if (reply.gained) lines.push(`+${reply.gained} XP and ${reply.gained} credits`);
    if (reply.promoted) lines.push(`Promoted to ${reply.rank.title}.`);
    const box = el("section", { class: "win" },
      step.desk && first ? el("h2", {}, "Your code is on the Desk") : null,
      el("p", {}, lines.join(". ") || `${again ? "Solved again." : "Still passing."}${step.desk ? " The Desk now uses this version." : ""}`),
      first || again ? el("p", {}, "The hints and solutions are open for the rest of the day.") : null);
    const actions = el("div", { class: "row" });
    if (step.desk) actions.append(el("a", { class: "button primary", href: `#/desk/${step.desk}` }, "See it trade"));
    if (context.following) actions.append(el("a", { class: step.desk ? "button" : "button primary", href: `#/unit/${unit.id}/${context.following.id}` }, `Next: ${context.following.title}`));
    actions.append(el("button", { onclick: () => tabs.show("Solutions") }, "Compare solutions"));
    box.append(actions);
    results.append(box);
    if (reply.speed) results.append(speedBox());
    drawTask(reply);
    await refresh();
    if (first || again) box.firstElementChild.after(el("p", {}, outcome()));
  }

  function outcome() {
    const main = context.unit.steps.find((item) => item.id === step.of);
    if (main) return `${levelName(mastery)}. ${main.title} is now: ${levelName(main.state.mastery).toLowerCase()}.`;
    return `${levelName(mastery)}.${mastery.due ? ` It comes back ${when(mastery.due, context.unit.today)} for review ${mastery.reviews + 1} of ${mastery.of}.` : ""}`;
  }

  function speedBox() {
    const out = el("div", { "aria-live": "polite" });
    const go = el("button", { onclick: async () => {
      go.disabled = true;
      out.replaceChildren(el("p", { class: "quiet" }, "Running…"));
      try {
        const reply = await api(`${base}/speed`, {});
        history = reply.history;
        const ok = reply.result.passed;
        out.replaceChildren(el("p", { class: ok ? "good" : "warn" }, ok
          ? `✓ Passed in ${reply.seconds} s.${reply.gained ? ` +${reply.gained} XP.` : ""}${drawsLine ? " On the Desk, your code no longer adds 3 ms to each order." : ""}`
          : reply.result.status === "timeout" ? `✕ Stopped at the ${reply.limit} s limit. Your answer is still correct, just not fast enough for this size.`
            : `✕ ${reply.result.message || "The answers were wrong at this size."}`));
        if (reply.promoted) toast(`Promoted to ${reply.rank.title}.`);
        await refresh();
      } catch (error) { out.replaceChildren(el("p", { class: "warn" }, error.message)); }
      go.disabled = false;
    } }, "Run the speed trial");
    return el("section", { class: "speed" }, el("h2", {}, "Improve it: speed trial"),
      el("p", {}, label(step.speed_title || "The same task with much bigger inputs"), drawsLine ? ". Passing makes the desk faster." : "."), go, out);
  }
  if (passed && step.speed_title) results.append(speedBox());

  async function startBlank() {
    await keeper.save();
    try {
      const reply = await api(`${base}/blank`, {});
      keeper.saved = reply.saved;
      history = reply.history;
      fresh = reply.fresh;
      editor.setValue(reply.starter);
      results.replaceChildren(...(fresh ? freshStart() : [el("p", {}, passed && step.desk
        ? "Your passing version is kept under Versions, and the Desk still runs it."
        : "Your earlier code is kept under Versions.")]));
      if (!hints.hidden) drawHints();
      if (!solutions.hidden) drawSolutions();
      if (!versions.hidden) drawVersions();
      editor.focus();
    } catch (error) { toast(error.message); }
  }

  return () => keeper.stop();
}

// A SQL problem's tables and the rows that the first sample test wants from them.
function sampleTables({ sample, returns }) {
  return [
    el("h3", {}, sample.tables.length > 1 ? "Tables" : "Table"),
    el("div", { class: "tables" }, sample.tables.map((table) => dataTable(table, { typed: true }))),
    el("h3", {}, "Your query should return"),
    dataTable({ columns: returns, rows: sample.rows }),
  ];
}
