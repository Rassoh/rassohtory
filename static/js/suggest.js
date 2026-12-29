// Suggestions in the Python editor: a list after a dot, and what goes inside a call's brackets.
// The server reads the code to work out what each name is. It never runs it.

import { api, el } from "./ui.js";

const WORD = /[A-Za-z_]\w*$/;
const DOTTED = /[\w)\]}"'\s]\.$/;      // a dot after something that can have calls
let tip = null;                        // { node, line, ch, editor }: only one at a time

export function suggestions(editor) {
  editor.on("inputRead", (cm, change) => {
    if (change.origin !== "+input" || cm.state.completionActive?.widget) return;
    const { line, ch } = cm.getCursor();
    const before = cm.getLine(line).slice(0, ch);
    const start = ch - (WORD.exec(before)?.[0].length || 0);
    // After the dot, or at the first letter behind it if the list isn't there.
    if (ch - start <= 1 && DOTTED.test(before.slice(0, start)) && isCode(cm, line, start)) openList(cm);
  });
  editor.on("changes", (cm, changes) => {
    if (changes.some((change) => change.origin !== "setValue" && /[(,]/.test(change.text.join("")))) showCall(cm);
  });
  editor.on("cursorActivity", (cm) => { if (tip?.editor === cm) keepCall(cm); });
  editor.on("scroll", hideCall);
  editor.on("blur", hideCall);
  // Loading what it needs takes a moment, and NumPy and pandas a few seconds, so do that before the first dot.
  const big = /^import (?:numpy as np|pandas as pd)$/m.exec(editor.getValue())?.[0];
  setTimeout(() => (big ? ask("names", `${big}\n${big.slice(-2)}.`, { line: 1, ch: 3 }) : ask("names", "[].", { line: 0, ch: 3 })), 400);
}

window.addEventListener("hashchange", hideCall);

// Whether the character before this place is code, not part of a string, a comment or a number.
const isCode = (cm, line, ch) => !/string|comment|number/.test(cm.getTokenTypeAt({ line, ch }) || "");

// An older server, or one that has stopped, simply has no suggestions.
const ask = (want, code, { line, ch }) => api("/api/suggest", { want, code, line: line + 1, column: ch }).catch(() => ({}));

// ---------- the list ----------

export function openList(cm) {
  const cursor = cm.getCursor();
  const typed = WORD.exec(cm.getLine(cursor.line).slice(0, cursor.ch))?.[0] || "";
  if (!isCode(cm, cursor.line, cursor.ch) && !DOTTED.test(cm.getLine(cursor.line).slice(0, cursor.ch))) return;
  const from = { line: cursor.line, ch: cursor.ch - typed.length };
  // Ask once, without the letters typed so far. Typing more only shortens the list.
  const lines = cm.getValue().split("\n");
  lines[from.line] = lines[from.line].slice(0, from.ch) + lines[from.line].slice(cursor.ch);
  const dotted = lines[from.line][from.ch - 1] === ".";
  const answer = ask("names", lines.join("\n"), from);
  cm.showHint({
    completeSingle: false,
    hint: async () => {
      const { items = [], needs = [] } = await answer;
      const to = cm.getCursor();
      const text = cm.getLine(from.line).slice(from.ch, to.ch);
      const left = items.filter((item) => item.name.toLowerCase().startsWith(text.toLowerCase()) && (dotted || text || item.kind !== "keyword"));
      // Nothing to suggest once the only match is typed out, and Enter should make a new line.
      const list = left.length === 1 && left[0].name === text ? [] : left.map((item) => ({ item, render: drawItem, hint: pick }));
      const data = { list, from, to };
      CodeMirror.on(data, "shown", () => addNote(needs));
      return data;
    },
  });
}

function drawItem(row, _data, { item }) {
  row.append(el("code", {}, item.call), el("span", {}, item.about));
}

function addNote(needs) {
  const list = document.querySelector(".CodeMirror-hints");
  if (list && needs.length) list.append(el("li", { class: "hint-note", role: "presentation" }, missing(needs)));
}

const missing = (needs) => el("span", {}, "Not imported yet. Add this at the top: ", ...needs.map((line) => el("code", {}, line)));

function pick(cm, data, { item }) {
  const to = cm.getCursor();
  const bracket = cm.getLine(to.line)[to.ch] === "(";
  const brackets = item.runs && !bracket;
  cm.replaceRange(item.name + (brackets ? "()" : ""), data.from, to, "complete");
  if (brackets && item.takes) cm.setCursor({ line: to.line, ch: data.from.ch + item.name.length + 1 });
}

// ---------- what goes inside the brackets ----------

// The nearest round bracket that's still open before the cursor.
function openBracket(cm) {
  let at = cm.getCursor();
  for (let depth = 0; depth < 20; depth += 1) {
    const found = cm.scanForBracket(at, -1, undefined, { maxScanLines: 40 });
    if (!found) return null;
    if (found.ch === "(") return found.pos;
    at = found.pos;
  }
  return null;
}

let asked = 0;
async function showCall(cm) {
  const open = openBracket(cm);
  if (!open || !cm.hasFocus()) { hideCall(); return; }
  if (tip?.editor === cm && tip.line === open.line && tip.ch === open.ch) return;
  const mine = asked += 1;
  const { call, about, needs = [] } = await ask("call", cm.getValue(), cm.getCursor());
  const now = openBracket(cm);
  if (mine !== asked || !now || now.line !== open.line || now.ch !== open.ch || !cm.hasFocus()) return;
  hideCall();
  if (!call) return;
  const node = el("div", { class: "call-tip", role: "status" }, el("code", {}, call), about && el("span", {}, about), needs.length > 0 && missing(needs));
  document.body.append(node);
  tip = { node, editor: cm, ...open, keys: { Esc: hideCall } };
  cm.addKeyMap(tip.keys);
  // Above the line, or below it when there's no room.
  const name = cm.getLine(open.line).slice(0, open.ch).match(WORD)?.[0].length || 0;
  const place = cm.charCoords({ line: open.line, ch: open.ch - name }, "window");
  const box = node.getBoundingClientRect();
  const top = place.top - box.height - 6;
  node.style.top = `${top > 4 ? top : place.bottom + 6}px`;
  node.style.left = `${Math.max(8, Math.min(place.left, innerWidth - box.width - 8))}px`;
}

function keepCall(cm) {
  const open = openBracket(cm);
  if (open && open.line === tip.line && open.ch === tip.ch) return;
  hideCall();
  if (open) showCall(cm);      // back in the call around the one that just ended
}

function hideCall() {
  asked += 1;
  if (!tip) return;
  tip.node.remove();
  tip.editor.removeKeyMap(tip.keys);
  tip = null;
}
