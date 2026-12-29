// For the app's own window. In a browser there is no bridge and none of this does anything.

const bridge = () => window.pywebview?.api;

// While some typing hasn't been saved, closing the window saves it first.
let waiting = false;
export function unsavedTyping(now) {
  if (now === waiting) return;
  waiting = now;
  bridge()?.unsaved?.(now);
}

const ZOOM = "aegis-zoom";
const STEPS = [0.67, 0.75, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2];
const zoomNow = () => Number(localStorage.getItem(ZOOM)) || 1;

function zoom(level) {
  localStorage.setItem(ZOOM, level);
  bridge().zoom(level);
}

// The keys a browser window has that the app's own window doesn't.
function shortcuts(event) {
  const [held, other] = navigator.platform.startsWith("Mac") ? [event.metaKey, event.ctrlKey] : [event.ctrlKey, event.metaKey];
  if (!held || other || event.altKey || event.defaultPrevented || !bridge()?.zoom) return;
  const act = {
    "=": () => zoom(STEPS.find((step) => step > zoomNow()) || STEPS.at(-1)),
    "-": () => zoom(STEPS.findLast((step) => step < zoomNow()) || STEPS[0]),
    0: () => zoom(1),
    r: () => location.reload(),
    "[": () => history.back(),
    "]": () => history.forward(),
  }[event.key === "+" ? "=" : event.key];
  if (!act) return;
  event.preventDefault();
  act();
}

export function startWindow() {
  window.addEventListener("keydown", shortcuts);
  window.addEventListener("pywebviewready", () => {
    if (waiting) bridge().unsaved(true);
    if (zoomNow() !== 1) bridge().zoom?.(zoomNow());
  });
}
