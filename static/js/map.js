import { api, el, icon, ring, svg, plural, tag, toast } from "./ui.js";
import { refreshStanding } from "./main.js";
import { dueCard, proofCard, stageList } from "./mastery.js";
import { pathCard } from "./path.js";

const NODE = { width: 164, height: 78, across: 14, down: 42 };
const STATUS = { complete: "Complete", open: "Open", locked: "Locked", planned: "Coming later" };

export async function showMap(page, selected) {
  const game = await api("/api/game");
  await refreshStanding(game);
  const byId = new Map(game.units.map((unit) => [unit.id, unit]));
  const next = byId.get(game.path?.next)
    || game.units.find((unit) => unit.status === "open" && !unit.known && (unit.started || unit.finished > 0))
    || game.units.find((unit) => unit.status === "open" && !unit.known && unit.start !== "review")
    || game.units.find((unit) => unit.status === "open" && !unit.known);

  const start = byId.get(selected) || next || game.units[0];
  const area = el("div", {});
  const detail = el("section", { class: "card detail" });
  const about = el("div", { class: "track-about" });
  const path = pathCard(game, (id) => { show(byId.get(id).track); choose(id); }, () => showMap(page));
  const trees = skillTrees(game.tracks, (id) => show(id), tracksOnPath(game, byId));
  function show(trackId) {
    trees.querySelectorAll(".track").forEach((node) => node.setAttribute("aria-pressed", String(node.dataset.id === trackId)));
    about.replaceChildren(...aboutTrack(game.tracks.find((track) => track.id === trackId)));
    const units = game.units.filter((unit) => unit.track === trackId);
    area.replaceChildren(drawTree(units, byId, choose));
    choose((units.includes(start) && start.id) || units.find((unit) => unit.status === "open")?.id || units[0]?.id);
  }
  const choose = (id) => {
    const unit = byId.get(id);
    page.querySelectorAll(".node").forEach((node) => node.setAttribute("aria-pressed", node.dataset.id === unit?.id));
    if (unit) drawDetail(detail, unit, game);
  };

  const due = dueCard(game.reviews, game.today);
  page.className = "map-page";
  page.replaceChildren(
    el("aside", { class: "side" }, path, ...(game.reviews.due.length ? [due, detail] : [detail, due]), progressCard(game)),
    el("section", {},
      game.broken.length > 0 && el("p", { class: "problem-note" }, `Some lesson files couldn't be read: ${game.broken.join(" ")}`),
      trees, about, area));
  show(start.track);
}

function progressCard({ counts }) {
  const kinds = [["lessons", "Lessons and videos", "blue"], ["questions", "Questions", "orange"], ["problems", "Problems", "green"], ["mastered", "Mastered", "green"]];
  const steps = kinds.slice(0, 3);      // mastering a problem isn't an extra step
  const done = steps.reduce((sum, [name]) => sum + counts[name].done, 0);
  const total = steps.reduce((sum, [name]) => sum + counts[name].total, 0);
  return el("section", { class: "card" }, el("p", { class: "quiet" }, "Your progress"),
    el("p", { class: "big" }, `${Math.round((100 * done) / Math.max(1, total))}%`),
    el("div", { class: "tally" }, kinds.map(([name, title, tone]) => el("div", {},
      ring(counts[name].done / Math.max(1, counts[name].total), tone), el("span", {}, title), el("span", {}, `${counts[name].done}/${counts[name].total}`)))));
}

const unitLink = (unit) => `#/unit/${unit.id}${unit.next ? `/${unit.next}` : ""}`;

function drawDetail(detail, unit, game) {
  const track = game.tracks.find((item) => item.id === unit.track);
  const parts = [
    el("p", { class: "quiet" }, `${track.title}. ${STATUS[unit.status]}`),
    el("h2", {}, unit.title),
    el("p", {}, unit.summary),
  ];
  if (unit.unlocks) parts.push(el("p", { class: "quiet" }, `In trading: ${unit.unlocks}`));
  if (unit.waiting_for.length && unit.status === "locked") parts.push(el("p", {}, `Finish ${unit.waiting_for.join(" and ")} first.`));
  if (unit.upgrade) parts.push(el("p", {}, "Opens when you buy the ", el("a", { href: "#/desk/upgrades" }, unit.upgrade), " for your desk."));
  if (unit.status === "planned") parts.push(el("p", {}, "The lessons for this topic are still being written."));
  if (unit.status === "open" || unit.status === "complete") {
    parts.push(el("a", { class: "button primary", href: unitLink(unit) },
      unit.status === "complete" ? "Review" : unit.finished ? "Continue" : "Start"),
    stageList(unit.stages), el("p", { class: "quiet" }, `${unit.mastered} of ${plural(unit.problems, "problem")} mastered`));
  }
  if (unit.proof.length) parts.push(proofCard({ ...unit, complete: unit.status === "complete" }));
  const inside = [];
  if (unit.topics?.length) inside.push(el("ul", { class: "topics" }, unit.topics.map((topic) => el("li", {}, topic))));
  if (unit.practice?.length) {
    inside.push(el("h3", {}, unit.status === "planned" ? "Problems planned" : "Problems"), el("ul", { class: "topics" }, unit.practice.map((name) => el("li", {}, name))));
  }
  const elsewhere = (unit.requires || []).map((id) => game.units.find((item) => item.id === id)).filter((item) => item && item.track !== unit.track);
  if (elsewhere.length) inside.push(el("p", { class: "quiet" }, `Builds on ${elsewhere.map((item) => item.title).join(" and ")} from another tree.`));
  if (inside.length) parts.push(el("details", { class: "inside", open: unit.status === "planned" }, el("summary", {}, "What's inside"), ...inside));
  if (unit.status === "locked" || (unit.status === "open" && unit.start !== "new") || unit.known) {
    parts.push(el("button", { class: "quiet-button", onclick: async () => {
      await api("/api/known", { unit: unit.id, known: !unit.known });
      toast(unit.known ? "Back on your list." : "Marked as known. Topics after it are open.");
      showMap(document.querySelector("#page"), unit.id);
    } }, unit.known ? "Put it back on my list" : unit.proof.length ? "Skip it without proof" : "I already know this"));
  }
  detail.replaceChildren(...parts);
}

// ---------- the skill trees, left to right ----------

const TREE = { width: 178, height: 84, across: 30, down: 12 };

// The trees that the path leads through, in the order it reaches them.
const tracksOnPath = ({ path }, byId) => [...new Set((path?.units || []).map((id) => byId.get(id)?.track))];

function skillTrees(tracks, choose, onPath) {
  const byId = new Map(tracks.map((track) => [track.id, track]));
  const depthOf = (track, seen = []) => (seen.includes(track.id) ? 0
    : Math.max(0, ...(track.requires || []).filter((id) => byId.has(id)).map((id) => 1 + depthOf(byId.get(id), [...seen, track.id]))));
  const columns = [];
  for (const track of tracks) (columns[depthOf(track)] ||= []).push(track);
  const tallest = Math.max(...columns.map((column) => column.length));
  const width = columns.length * (TREE.width + TREE.across) - TREE.across;
  const height = tallest * (TREE.height + TREE.down) - TREE.down;
  const place = new Map();
  columns.forEach((column, level) => {
    // Keep each tree level with the ones it follows, so the lines don't cross.
    const pull = (track) => Math.min(...(track.requires || []).map((id) => place.get(id)?.y ?? 0));
    const turn = (track) => (onPath.includes(track.id) ? onPath.indexOf(track.id) : onPath.length);
    [...column].sort((a, b) => pull(a) - pull(b) || turn(a) - turn(b)).forEach((track, index) => place.set(track.id, {
      x: level * (TREE.width + TREE.across),
      y: (height - column.length * (TREE.height + TREE.down) + TREE.down) / 2 + index * (TREE.height + TREE.down),
    }));
  });
  const lines = svg("svg", { width, height, viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
  for (const track of tracks) {
    for (const id of (track.requires || []).filter((item) => byId.has(item))) {
      const from = place.get(id);
      const to = place.get(track.id);
      const [x1, y1, y2] = [from.x + TREE.width, from.y + TREE.height / 2, to.y + TREE.height / 2];
      const middle = x1 + TREE.across / 2;
      lines.append(svg("path", { class: byId.get(id).earned ? "edge lit" : "edge", d: `M${x1},${y1}C${middle},${y1} ${middle},${y2} ${to.x},${y2}` }));
    }
  }
  const nodes = tracks.map((track) => {
    const { x, y } = place.get(track.id);
    return el("button", { class: `track ${track.earned ? "earned" : ""} ${track.written ? "" : "planned"} ${onPath.includes(track.id) ? "on-path" : ""}`, "data-id": track.id, onclick: () => choose(track.id),
      style: `left:${x}px;top:${y}px;width:${TREE.width}px;height:${TREE.height}px` },
    el("b", {}, track.title), el("small", {}, track.role),
    el("span", { class: "bar" }, el("i", { style: `width:${Math.round((100 * track.done) / Math.max(1, track.topics))}%` })));
  });
  return el("div", { class: "tree-scroll" }, el("div", { class: "tree", style: `width:${width}px;height:${height}px` }, lines, ...nodes));
}

function aboutTrack(track) {
  const facts = [`${track.done} of ${plural(track.topics, "topic")} done`];
  if (track.written < track.topics) facts.push(`${track.topics - track.written} still to be written`);
  if (track.problems) facts.push(`${track.mastered} of ${plural(track.problems, "problem")} mastered`);
  return [
    el("p", {}, track.earned ? "You finished this tree and earned the role of " : "Finish every topic here for the role of ", el("b", {}, track.role), `. ${facts.join(", ")}.`),
    track.adds.length ? el("div", { class: "row tags" }, el("span", { class: "quiet" }, "On the Desk:"),
      ...track.adds.map((item) => tag(`${item.got ? "✓ " : ""}${item.title}`, item.got ? "green" : ""))) : "",
  ];
}

// ---------- layout: each topic sits one row below the deepest topic it needs ----------

function layout(units) {
  const byId = new Map(units.map((unit) => [unit.id, unit]));
  const depth = new Map();
  const depthOf = (unit, seen = new Set()) => {
    if (depth.has(unit.id)) return depth.get(unit.id);
    if (seen.has(unit.id)) return 0;       // a loop in the data must not hang the page
    seen.add(unit.id);
    const parents = (unit.requires || []).map((id) => byId.get(id)).filter(Boolean);
    const value = parents.length ? 1 + Math.max(...parents.map((parent) => depthOf(parent, seen))) : 0;
    depth.set(unit.id, value);
    return value;
  };
  const rows = [];
  for (const unit of units) (rows[depthOf(unit)] ||= []).push(unit);
  const widest = Math.max(...rows.map((row) => row.length));
  const width = widest * (NODE.width + NODE.across) - NODE.across;
  const place = new Map();
  rows.forEach((row, level) => {
    const pull = (unit) => {
      const spots = (unit.requires || []).map((id) => place.get(id)?.x).filter((x) => x !== undefined);
      return spots.length ? spots.reduce((a, b) => a + b, 0) / spots.length : width / 2;
    };
    const ordered = row.map((unit) => [pull(unit), unit]).sort((a, b) => a[0] - b[0]);
    const rowWidth = row.length * (NODE.width + NODE.across) - NODE.across;
    const start = (width - rowWidth) / 2;
    ordered.forEach(([, unit], index) => place.set(unit.id, {
      x: start + index * (NODE.width + NODE.across), y: level * (NODE.height + NODE.down),
    }));
  });
  return { place, width, height: rows.length * (NODE.height + NODE.down) - NODE.down };
}

// Down, across, down, with rounded corners.
function elbow(x1, y1, x2, y2, bend) {
  const side = Math.sign(x2 - x1);
  const r = Math.min(10, Math.abs(x2 - x1) / 2);
  const y = y1 + bend;
  return `M${x1},${y1}V${y - r}Q${x1},${y} ${x1 + side * r},${y}H${x2 - side * r}Q${x2},${y} ${x2},${y + r}V${y2}`;
}

function drawTree(units, byId, choose) {
  const { place, width, height } = layout(units);
  const lines = svg("svg", { width, height, viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
  const reaches = (id, goal) => (byId.get(id)?.requires || []).some((up) => up === goal || reaches(up, goal));
  for (const unit of units) {
    for (const id of unit.requires || []) {
      // Skip a line that another topic already implies, to keep the map readable.
      if (unit.requires.some((sibling) => sibling !== id && reaches(sibling, id))) continue;
      const from = place.get(id);
      const to = place.get(unit.id);
      if (!from) continue;
      const x1 = from.x + NODE.width / 2;
      const y1 = from.y + NODE.height;
      const x2 = to.x + NODE.width / 2;
      const bend = to.y - y1 - NODE.down / 2;   // turn just above the lower topic
      const parent = byId.get(id);
      const lit = parent.status === "complete" || parent.known;
      lines.append(svg("path", { class: lit ? "edge lit" : "edge",
        d: elbow(x1, y1, x2, to.y, bend) }));
    }
  }
  const nodes = units.map((unit) => {
    const { x, y } = place.get(unit.id);
    const share = unit.needed ? unit.finished / unit.needed : 0;
    const status = unit.known ? "Known" : unit.proven ? "Proven" : unit.status === "open" ? `${unit.finished} of ${unit.needed}` : STATUS[unit.status];
    return el("button", { class: `node ${unit.status} ${unit.known ? "known" : ""}`, "data-id": unit.id, "data-track": unit.track,
      style: `left:${x}px;top:${y}px;width:${NODE.width}px;height:${NODE.height}px`, onclick: () => choose(unit.id) },
    el("b", { class: unit.title.length > 42 && "long" }, unit.title),
    el("span", {}, unit.known ? ring(1) : unit.status === "locked" || unit.status === "planned" ? icon(unit.upgrade ? "rack" : "lock") : ring(share), status));
  });
  return el("div", { class: "tree-scroll" },
    el("div", { class: "tree", style: `width:${width}px;height:${height}px` }, lines, ...nodes));
}
