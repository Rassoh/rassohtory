// Small helpers shared by every page: building elements, talking to the server,
// Markdown and code colouring. Text is always added as text, never as HTML.

export const $ = (selector, root = document) => root.querySelector(selector);

export function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  apply(node, attributes);
  node.append(...children.flat().filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

export function svg(tag, attributes = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  apply(node, attributes);
  node.append(...children.flat());
  return node;
}

function apply(node, attributes) {
  for (const [name, value] of Object.entries(attributes)) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : value);
  }
}

export class ServerGone extends Error {}
// Shown when this page is newer than the server that is still running.
export const REOPEN = "Aegis Quant has been updated. Close this window and open the app again to finish.";

export async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    keepalive: path.includes("/draft"),   // lets the last save finish as the window closes
  };
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ServerGone("Aegis Quant has stopped running. Open the app again to carry on. Anything you type here is kept.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || (response.status === 404
      ? REOPEN
      : `Something went wrong (${response.status}).`));
  }
  return data;
}

export function banner(message) {
  $("#banner").textContent = message || "";
  $("#banner").hidden = !message;
}

let toastTimer;
export function toast(message) {
  $("#toast").textContent = message;
  $("#toast").classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $("#toast").classList.remove("show"), 3500);
}

const MAC = navigator.platform.startsWith("Mac");
// How a keyboard shortcut is written on this computer: ⌘Return or Ctrl+Enter.
export const shortcut = (key) => (MAC ? `⌘${key}` : `Ctrl+${key === "Return" ? "Enter" : key}`);

export const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;
export const cents = (value) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value)}¢`;
// Dollars once the amount is large, for totals over many days.
export const money = (value) => (Math.abs(value) < 1000 ? cents(value) : `${value > 0 ? "+" : "−"}$${(Math.abs(value) / 100).toLocaleString("en-AU", { minimumFractionDigits: value % 100 ? 2 : 0 })}`);

// ---------- icons and progress rings ----------

const ICONS = {
  back: "M15 5l-7 7 7 7", next: "M9 5l7 7-7 7", check: "M5 12.5l4.5 4.5L19 7.5", lock: "M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6z",
  task: "M6 3h9l4 4v14H6zM9 10h7M9 14h7", versions: "M4 12a8 8 0 1 0 2.5-5.8L4 8.5M4 4v4.5h4.5M12 8v4.5l3 1.5",
  hint: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9V15h7v-1.1A6 6 0 0 0 12 3z", play: "M8 5l11 7-11 7z", pause: "M8 5v14M16 5v14",
  feed: "M3 12h4l3-7 4 14 3-7h4", line: "M4 17c4 0 5-10 9-10s3 6 7 6", brain: "M8 6L3 12l5 6M16 6l5 6-5 6", clock: "M12 7v5l3 2M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z",
  rack: "M4 4h16v7H4zM4 13h16v7H4zM8 7.5h.01M8 16.5h.01M12 7.5h5M12 16.5h5", coin: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM14.5 9.5a3 3 0 1 0 0 5",
  shield: "M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z",
  bank: "M4 19h16M6 16V9M12 16V5M18 16v-5", book: "M12 6c-2-1.5-5-2-8-2v14c3 0 6 .5 8 2 2-1.5 5-2 8-2V4c-3 0-6 .5-8 2zM12 6v14",
};
export const icon = (name) => svg("svg", { class: "icon", viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("path", { d: ICONS[name] }));

// A small ring that fills up. A full one becomes a tick.
export function ring(share, tone = "") {
  if (share >= 1) {
    return svg("svg", { class: "ring full", viewBox: "0 0 20 20", "aria-hidden": "true" },
      svg("circle", { cx: 10, cy: 10, r: 9 }), svg("path", { d: "M6 10.300l2.800 2.800L14 7.500" }));
  }
  const around = 2 * Math.PI * 7.5;
  return svg("svg", { class: `ring ${tone}`, viewBox: "0 0 20 20", "aria-hidden": "true" },
    svg("circle", { class: "track", cx: 10, cy: 10, r: 7.5 }),
    svg("circle", { class: "fill", cx: 10, cy: 10, r: 7.5, transform: "rotate(-90 10 10)", "stroke-dasharray": `${share * around} ${around}` }));
}

export const tag = (text, tone = "") => el("span", { class: `tag ${tone}` }, text);
export const LEVELS = { warmup: ["Warm-up", "blue"], easy: ["Easy", "green"], medium: ["Medium", "yellow"], hard: ["Hard", "red"] };

// ---------- code and Markdown ----------

const MODES = { python: "python", py: "python", "": "python", sql: "text/x-sqlite" };

export function codeBlock(source, language = "python") {
  const code = el("code");
  if (language in MODES) CodeMirror.runMode(source.replace(/\n$/, ""), MODES[language], code);
  else code.textContent = source.replace(/\n$/, "");
  return el("pre", { class: "code cm-s-aegis" }, code);
}

function inline(text) {
  const parts = [];
  const pattern = /`([^`]+)`|\*\*(.+?)\*\*|\*([^*\s][^*]*?)\*|\[([^\]]+)\]\((https:\/\/[^\s)]+)\)/g;
  let from = 0;
  for (const match of text.matchAll(pattern)) {
    parts.push(text.slice(from, match.index));
    if (match[1] !== undefined) parts.push(el("code", {}, match[1]));
    else if (match[2] !== undefined) parts.push(el("strong", {}, ...inline(match[2])));
    else if (match[3] !== undefined) parts.push(el("em", {}, ...inline(match[3])));
    else parts.push(el("a", { href: match[5], target: "_blank", rel: "noopener" }, match[4]));
    from = match.index + match[0].length;
  }
  parts.push(text.slice(from));
  return parts.filter((part) => part !== "");
}

const cells = (row) => row.trim().replace(/^\||\|$/g, "").split("|").map((cell) => cell.trim());

export function markdown(source) {
  const box = el("div", { class: "md" });
  const lines = (source || "").split("\n");
  let i = 0;
  const starts = /^(```|#{1,4} |[-*] |\d+\. |\|)/;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i += 1; continue; }
    if (line.startsWith("```")) {
      const body = [];
      for (i += 1; i < lines.length && !lines[i].startsWith("```"); i += 1) body.push(lines[i]);
      i += 1;
      box.append(codeBlock(body.join("\n"), line.slice(3).trim()));
    } else if (/^#{1,4} /.test(line)) {
      box.append(el("h3", {}, ...inline(line.replace(/^#+ /, ""))));
      i += 1;
    } else if (/^([-*]|\d+\.) /.test(line)) {
      const ordered = /^\d/.test(line);
      const list = el(ordered ? "ol" : "ul");
      while (i < lines.length && /^([-*]|\d+\.) /.test(lines[i])) {
        let item = lines[i].replace(/^([-*]|\d+\.) /, "");
        for (i += 1; i < lines.length && /^\s+\S/.test(lines[i]); i += 1) item += ` ${lines[i].trim()}`;
        list.append(el("li", {}, ...inline(item)));
      }
      box.append(list);
    } else if (line.startsWith("|") && /^\|[\s:|-]+\|?$/.test(lines[i + 1] || "")) {
      const head = el("tr", {}, cells(line).map((cell) => el("th", {}, ...inline(cell))));
      const body = el("tbody");
      for (i += 2; i < lines.length && lines[i].startsWith("|"); i += 1) {
        body.append(el("tr", {}, cells(lines[i]).map((cell) => el("td", {}, ...inline(cell)))));
      }
      box.append(el("table", {}, el("thead", {}, head), body));
    } else {
      const paragraph = [line];
      for (i += 1; i < lines.length && lines[i].trim() && !starts.test(lines[i]); i += 1) paragraph.push(lines[i]);
      box.append(el("p", {}, ...inline(paragraph.join(" "))));
    }
  }
  return box;
}

// Rows from a database. `count` is how many there are when only the first few were sent.
// `typed` columns look like "id INTEGER".
export function dataTable({ name, columns, rows, count = rows.length }, { most = 12, typed = false } = {}) {
  const side = columns.map((_, index) => rows.some((row) => typeof row[index] === "number") ? "num" : "");
  const cell = (value, index) => el("td", { class: side[index] }, value === null ? el("span", { class: "quiet" }, "NULL") : String(value));
  const hidden = count - Math.min(rows.length, most);
  return el("figure", { class: "data" },
    name ? el("figcaption", {}, el("code", {}, name)) : null,
    el("div", {}, el("table", {},
      el("thead", {}, el("tr", {}, columns.map((column, index) => el("th", { class: side[index] },
        ...(typed ? [column.split(" ")[0], el("small", {}, column.split(" ").slice(1).join(" "))] : [column]))))),
      el("tbody", {}, rows.slice(0, most).map((row) => el("tr", {}, row.map(cell)))))),
    !count ? el("p", { class: "quiet" }, "No rows") : hidden > 0 ? el("p", { class: "quiet" }, `and ${plural(hidden, "more row")}`) : null);
}

// Like markdown(), but for a short label that sits inside other text.
export const label = (source) => el("span", {}, ...inline(source || ""));
