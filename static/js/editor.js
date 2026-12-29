// The Python editor and its autosave, shared by the problem and desk pages.

import { indentKeys, stepOut } from "./indent.js";
import { openList, suggestions } from "./suggest.js";
import { api, banner, el, icon, toast, ServerGone } from "./ui.js";
import { unsavedTyping } from "./window.js";

export function makeEditor(holder, value, { run, submit, leaveTo, name, language = "python" }) {
  const editor = CodeMirror(holder, {
    value, mode: language === "sql" ? "text/x-sqlite" : { name: "python", version: 3 }, theme: "aegis", lineNumbers: true, indentUnit: 4, tabSize: 4,
    indentWithTabs: false, electricChars: false, matchBrackets: true, styleActiveLine: true,
    autoCloseBrackets: { override: true, triples: language === "sql" ? "" : "'\"", explode: "[]{}()" },
    extraKeys: {
      "Cmd-Enter": submit, "Ctrl-Enter": submit, "Cmd-'": run, "Ctrl-'": run,
      "Cmd-/": "toggleComment", "Ctrl-/": "toggleComment",
      ...indentKeys,
      ...(language === "python" && { "Ctrl-Space": openList }),
      Esc: () => leaveTo().focus(),   // a way out for keyboard users, since Tab indents
    },
  });
  if (language === "python") {
    editor.on("inputRead", stepOut);
    suggestions(editor);
  }
  editor.getInputField().setAttribute("aria-label", `${name}. Press Escape to leave the editor.`);
  let marked = null;
  editor.markLine = (line) => {
    if (marked !== null) editor.removeLineClass(marked, "background", "error-line");
    marked = line ? editor.addLineClass(line - 1, "background", "error-line") : null;
  };
  return editor;
}

// Work typed while the app isn't running waits in this window until it is back.
export const unsaved = (key) => localStorage.getItem(`aegis-unsaved:${key}`);

export function autosave(editor, { key, path, saved, starter, status }) {
  const spare = `aegis-unsaved:${key}`;
  let timer = null;
  let queue = Promise.resolve();
  const keeper = {
    saved,
    // One save at a time, so an older one can't land after a newer one.
    save() {
      clearTimeout(timer);
      timer = null;
      queue = queue.then(async () => {
        const code = editor.getValue();
        if (code === keeper.saved || (keeper.saved === null && code === starter)) { status.textContent = "Saved"; unsavedTyping(false); return; }
        try {
          await api(path, { code, based_on: keeper.saved });
          keeper.saved = code;
          localStorage.removeItem(spare);
          banner("");
          const same = editor.getValue() === code;
          status.textContent = same ? "Saved" : "Saving…";
          if (same) unsavedTyping(false);
        } catch (error) {
          localStorage.setItem(spare, code);
          status.textContent = "Kept in this window";
          banner(error.message);
          if (error instanceof ServerGone && document.contains(status)) timer = setTimeout(keeper.save, 5000);
        }
      });
      return queue;
    },
    async stop() {
      window.removeEventListener("pagehide", saveNow);
      document.removeEventListener("visibilitychange", saveNow);
      if (timer) await keeper.save();
      clearTimeout(timer);
    },
  };
  const saveNow = () => { if (timer) keeper.save(); };
  editor.on("change", () => {
    status.textContent = "Saving…";
    unsavedTyping(true);
    clearTimeout(timer);
    timer = setTimeout(keeper.save, 600);
  });
  window.addEventListener("pagehide", saveNow);
  document.addEventListener("visibilitychange", saveNow);
  if (localStorage.getItem(spare) !== null) keeper.save();
  return keeper;
}

// The list of kept versions. `open` swaps one into the editor after saving the current text.
export function versionList(history, describe, open) {
  if (!history.length) return [el("p", { class: "quiet" }, "Every version you run is kept here. Nothing yet.")];
  return [
    el("p", { class: "quiet" }, "Newest first. Opening one keeps what's in the editor now."),
    el("ul", { class: "versions" }, [...history].reverse().map((entry) => el("li", {},
      el("span", {}, el("b", {}, `Version ${entry.version}`), " ", describe(entry), el("small", {}, entry.at.replace("T", " "))),
      el("button", { onclick: () => open(entry.version) }, "Open")))),
  ];
}

export async function swapIn(editor, keeper, version, versionPath) {
  const { code } = await api(versionPath);
  if (code === editor.getValue()) { toast("That's what's in the editor already."); return; }
  await keeper.save();
  keeper.saved = null;      // makes the server keep the current text as its own version
  editor.setValue(code);
  await keeper.save();
  toast(`Version ${version} is in the editor.`);
}

export function tabbed(items) {
  const buttons = items.map(({ name, symbol, panel, onshow }) => el("button", { role: "tab", class: "pill", onclick: () => show(name) }, icon(symbol), name));
  function show(chosen) {
    items.forEach(({ name, panel, onshow }, index) => {
      buttons[index].setAttribute("aria-selected", String(name === chosen));
      panel.hidden = name !== chosen;
      if (name === chosen) onshow?.();
    });
  }
  show(items[0].name);
  return { bar: el("div", { class: "tabs", role: "tablist" }, buttons), show };
}
