// Draws the desk's line charts as SVG.

import { svg } from "./ui.js";

// `marks` are moments to point out, as { at, text }. A trade's `tone` can colour it. `when` names a place along the bottom.
export function plot({ width, height, tick, lines, trades = [], marks = [], band, zero, unit, name, when = (t) => `${t} ms`, dots = false }) {
  const pad = { left: 62, right: 10, top: 10, bottom: 22 };
  const flat = [...lines.flatMap(([, values]) => values.filter((value) => value !== null)), ...(zero ? [0] : [])];
  let low = Math.min(...flat);
  let high = Math.max(...flat);
  if (high - low < 4) { high += 2; low -= 2; }
  const count = lines[0][1].length;
  const x = (t) => pad.left + (t / Math.max(1, count - 1)) * (width - pad.left - pad.right);
  const y = (value) => pad.top + (1 - (value - low) / (high - low)) * (height - pad.top - pad.bottom);
  const chart = svg("svg", { width, height, viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": name });
  const rough = (high - low) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = Math.max(1, [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough));
  for (let value = Math.ceil(low / step) * step; value <= high; value += step) {
    chart.append(svg("line", { class: zero && value === 0 ? "zero" : "grid", x1: pad.left, x2: width - pad.right, y1: y(value), y2: y(value) }),
      svg("text", { x: pad.left - 8, y: y(value) + 4, "text-anchor": "end" }, unit(value)));
  }
  if (band) chart.append(svg("rect", { class: "trip", x: x(band[0]), y: pad.top, width: Math.max(3, x(band[1]) - x(band[0])), height: height - pad.top - pad.bottom }));
  const gap = count > 100 ? 100 : count > 60 ? 20 : count > 30 ? 10 : count > 12 ? 5 : 1;
  for (let t = 0; t < count; t += gap) chart.append(svg("text", { x: x(t), y: height - 5, "text-anchor": t === 0 ? "start" : t === count - 1 ? "end" : "middle" }, when(t)));
  for (const mark of marks) {
    chart.append(svg("line", { class: "mark", x1: x(mark.at), x2: x(mark.at), y1: pad.top, y2: height - pad.bottom }),
      svg("text", { class: "mark-text", x: x(mark.at) + 5, y: pad.top + 10 }, mark.text));
  }
  if (tick < count - 1) chart.append(svg("line", { class: "now", x1: x(tick), x2: x(tick), y1: pad.top, y2: height - pad.bottom }));
  for (const [kind, values] of lines) {
    const shown = values.slice(0, tick + 1);
    // A missing value leaves a gap in the line.
    const pieces = [[]];
    for (const [t, value] of shown.entries()) if (value === null) pieces.push([]); else pieces.at(-1).push(`${x(t).toFixed(1)},${y(value).toFixed(1)}`);
    for (const points of pieces) if (points.length) chart.append(svg("polyline", { class: `trace ${kind}`, points: points.join(" ") }));
    if (dots) for (const [t, value] of shown.entries()) chart.append(svg("circle", { class: `dot-mark ${kind}`, cx: x(t), cy: y(value), r: 4 }, svg("title", {}, `${when(t)}: ${unit(value)}`)));
  }
  for (const trade of trades) {
    const up = trade.side === "buy";
    const [cx, cy] = [x(trade.tick), y(trade.price)];
    chart.append(svg("path", { class: `trade ${trade.side} ${trade.tone || ""}`, d: up ? `M${cx},${cy + 3}l6,11h-12Z` : `M${cx},${cy - 3}l6,-11h-12Z` },
      svg("title", {}, `${up ? "Bought" : "Sold"} ${trade.shares} at ${trade.price}¢, ${trade.tick} ms. ${trade.reason}`)));
  }
  return chart;
}
