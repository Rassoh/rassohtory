// Indent keys that work the way VS Code's do: Tab, Shift+Tab, Backspace and Enter.

const STEP = 4;
const OPENS_BLOCK = ":";
const LEAVES_BLOCK = /^\s*(return|pass|break|continue|raise)\b/;
const lead = (text) => /^\s*/.exec(text)[0];
const width = (text) => CodeMirror.countColumn(text, null, STEP);
const nextStop = (column) => column + STEP - (column % STEP);
const lastStop = (column) => Math.max(0, column - (column % STEP || STEP));

// Runs `edit(position)` at every cursor, last first so earlier positions stay true.
function atCursors(cm, edit) {
  cm.operation(() => {
    if (cm.somethingSelected()) cm.replaceSelection("");
    cm.listSelections().map((range) => range.head).reverse().forEach(edit);
    cm.scrollIntoView(null);
  });
}

// In a line's leading spaces, go back to the previous indent. Elsewhere, one character.
function backspace(cm) {
  if (cm.somethingSelected()) return CodeMirror.Pass;
  const inLead = ({ line, ch }) => ch > 0 && !cm.getLine(line).slice(0, ch).trim();
  if (!cm.listSelections().every((range) => inLead(range.head))) return CodeMirror.Pass;
  atCursors(cm, ({ line, ch }) => {
    const before = cm.getLine(line).slice(0, ch);
    cm.replaceRange(" ".repeat(lastStop(width(before))), { line, ch: 0 }, { line, ch }, "+delete");
  });
}

// Moves every selected line one indent in or out, and keeps the same text selected.
function shift(cm, move) {
  const moved = new Map();
  cm.operation(() => {
    const ranges = cm.listSelections();
    for (const range of ranges) {
      const from = range.from();
      const to = range.to();
      const last = to.line > from.line && to.ch === 0 ? to.line - 1 : to.line;
      for (let line = from.line; line <= last; line += 1) {
        const text = cm.getLine(line);
        if (moved.has(line) || (!text.trim() && !range.empty())) continue;
        const old = lead(text);
        const spaces = " ".repeat(move(width(old)));
        moved.set(line, spaces.length - old.length);
        if (spaces !== old) cm.replaceRange(spaces, { line, ch: 0 }, { line, ch: old.length }, "+input");
      }
    }
    const place = ({ line, ch }) => ({ line, ch: ch === 0 ? 0 : Math.max(0, ch + (moved.get(line) || 0)) });
    cm.setSelections(ranges.map((range) => ({ anchor: place(range.anchor), head: place(range.head) })));
  });
}

function tab(cm) {
  const wholeLines = cm.listSelections().some((range) => range.anchor.line !== range.head.line
    || (!range.empty() && range.from().ch === 0 && range.to().ch === cm.getLine(range.to().line).length));
  if (wholeLines) { shift(cm, nextStop); return; }
  if (cm.somethingSelected()) cm.replaceSelection("");
  cm.execCommand("insertSoftTab");
}

// How far in the line after this cursor starts.
function indentAfter(cm, { line, ch }) {
  const text = cm.getLine(line);
  const before = text.slice(0, ch);
  const after = text.slice(ch).trim();
  const here = width(lead(before));
  if (cm.getMode().name !== "python") return here;
  const { state } = cm.getTokenAt({ line, ch }, true);
  if (state.tokenize.isString) return here;
  const inBracket = (at) => at.scopes[at.scopes.length - 1].type !== "py";
  if (inBracket(state) || inBracket(cm.getTokenAt({ line, ch: 0 }, true).state)) {
    const column = cm.getMode().indent(state, after);
    return typeof column === "number" ? column : here;
  }
  const code = cm.getLineTokens(line).filter((token) => token.end <= ch && token.type !== "comment" && token.string.trim());
  if (code.at(-1)?.string === OPENS_BLOCK) return nextStop(here);
  return LEAVES_BLOCK.test(before) && !after ? lastStop(here) : here;
}

function enter(cm) {
  atCursors(cm, (at) => {
    const text = cm.getLine(at.line);
    const inLead = !text.slice(0, at.ch).trim();
    if (inLead && text.trim()) {      // the code moves down with its own indent
      cm.replaceRange(`\n${lead(text)}`, at, { line: at.line, ch: lead(text).length }, "+input");
      return;
    }
    const spaces = " ".repeat(indentAfter(cm, at));
    const gap = lead(text.slice(at.ch)).length;
    cm.replaceRange(`\n${spaces}`, at, { line: at.line, ch: at.ch + gap }, "+input");
  });
}

// Typing the colon of else, elif, except or finally steps back out of the block above it,
// unless the line has been moved out by hand already.
export function stepOut(cm, change) {
  if (change.origin !== "+input" || change.text.join("\n") !== ":") return;
  const { line, ch } = cm.getCursor();
  const text = cm.getLine(line);
  if (!/^\s*(else|finally|(elif|except)\b.*)\s*:$/.test(text.slice(0, ch)) || text.slice(ch).trim()) return;
  let above = line - 1;
  while (above >= 0 && !cm.getLine(above).trim()) above -= 1;
  const old = lead(text);
  if (above < 0 || width(old) !== width(lead(cm.getLine(above)))) return;
  cm.replaceRange(" ".repeat(lastStop(width(old))), { line, ch: 0 }, { line, ch: old.length }, "+input");
}

export const indentKeys = {
  Tab: tab, "Shift-Tab": (cm) => shift(cm, lastStop),
  Backspace: backspace, "Shift-Backspace": backspace, Enter: enter,
};
