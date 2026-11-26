// SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
// SPDX-License-Identifier: AGPL-3.0-or-later
// The history charts, drawn as SVG with no library: a line of the average with a band from the
// lowest to the highest in each step, or columns. One quantity, one axis, per chart. A crosshair
// and a tooltip follow the pointer, and the arrow keys on a focused chart. Text goes in with
// textContent only.
"use strict";

window.PandaPwrCharts = (function drawingTheCharts() {
  const SVG_NAMESPACE = "http://www.w3.org/2000/svg";
  const PLOT_HEIGHT = 150;
  const AXIS_BAND = 22;
  const LEFT_GUTTER = 52;
  const RIGHT_PAD = 10;
  const TOP_PAD = 8;
  const NICE_FACTORS = [1, 2, 2.5, 5, 10];
  const TIME_STEPS = [300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400];

  function svgElement(name, attributes, parent) {
    const node = document.createElementNS(SVG_NAMESPACE, name);
    Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, String(value)));
    if (parent) {
      parent.appendChild(node);
    }
    return node;
  }

  function niceTicks(lowest, highest) {
    const span = highest - lowest || Math.abs(highest) || 1;
    const rough = span / 4;
    const magnitude = Math.pow(10, Math.floor(Math.log10(rough)));
    const step = NICE_FACTORS.map((factor) => factor * magnitude).find((nice) => nice >= rough);
    const first = Math.floor(lowest / step) * step;
    const count = Math.ceil((highest - first) / step - 1e-9) || 1;
    return Array.from({ length: count + 1 }, (_, index) => Number((first + index * step).toFixed(10)));
  }

  function decimalsFor(ticks) {
    const step = ticks.length > 1 ? ticks[1] - ticks[0] : 1;
    return Math.max(0, Math.min(4, -Math.floor(Math.log10(step) + 1e-9)));
  }

  function timeLabel(unixSeconds, spanSeconds) {
    const moment = new Date(unixSeconds * 1000);
    // Dates only when the chart spans days; "24 hours" is labelled by the time of day.
    if (spanSeconds > 1.5 * 86400) {
      return moment.toLocaleDateString([], { weekday: "short", day: "numeric" });
    }
    return moment.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function momentLabel(unixSeconds) {
    return new Date(unixSeconds * 1000).toLocaleString([], {
      weekday: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
    });
  }

  function timeTicks(first, before) {
    const span = before - first;
    const step = TIME_STEPS.find((candidate) => span / candidate <= 6) || 86400;
    const offset = new Date().getTimezoneOffset() * 60;
    const start = Math.ceil((first - offset) / step) * step + offset;
    const count = Math.floor((before - start) / step);
    return Array.from({ length: count + 1 }, (_, index) => start + index * step);
  }

  function frame(plot, historyDocument, lowest, highest, label) {
    plot.textContent = "";
    const width = Math.max(280, plot.clientWidth);
    const first = Date.parse(historyDocument.from) / 1000;
    const before = Date.parse(historyDocument.to) / 1000;
    const ticks = niceTicks(lowest, highest);
    const bottom = ticks[0];
    const top = ticks[ticks.length - 1];
    const svg = svgElement("svg", {
      width, height: PLOT_HEIGHT + AXIS_BAND + TOP_PAD, role: "img", "aria-label": label,
      tabindex: 0,
    }, plot);
    const x = (unixSeconds) =>
      LEFT_GUTTER + ((unixSeconds - first) / (before - first)) * (width - LEFT_GUTTER - RIGHT_PAD);
    const y = (value) => TOP_PAD + PLOT_HEIGHT - ((value - bottom) / (top - bottom)) * PLOT_HEIGHT;
    const decimals = decimalsFor(ticks);
    ticks.forEach((tick) => {
      svgElement("line", { x1: LEFT_GUTTER, x2: width - RIGHT_PAD, y1: y(tick), y2: y(tick),
        stroke: tick === bottom ? "var(--axis)" : "var(--grid)", "stroke-width": 1 }, svg);
      const text = svgElement("text", { x: LEFT_GUTTER - 6, y: y(tick) + 4, "text-anchor": "end",
        class: "axis-label" }, svg);
      text.textContent = tick.toFixed(decimals);
    });
    timeTicks(first, before).forEach((tick) => {
      const text = svgElement("text", { x: x(tick), y: TOP_PAD + PLOT_HEIGHT + 16,
        "text-anchor": "middle", class: "axis-label" }, svg);
      text.textContent = timeLabel(tick, before - first);
    });
    return { svg, x, y, width, first, before, plotTop: TOP_PAD, plotBottom: TOP_PAD + PLOT_HEIGHT };
  }

  function tooltip(plot) {
    const tip = document.createElement("div");
    tip.className = "tip";
    tip.hidden = true;
    plot.appendChild(tip);
    return function show(lines, left, top) {
      if (!lines) {
        tip.hidden = true;
        return;
      }
      tip.textContent = "";
      lines.forEach((line, index) => {
        const row = document.createElement(index === 0 ? "strong" : "span");
        row.textContent = line;
        tip.appendChild(row);
      });
      tip.hidden = false;
      const room = plot.clientWidth - tip.offsetWidth - 4;
      tip.style.left = `${Math.max(0, Math.min(room, left + 12))}px`;
      tip.style.top = `${Math.max(0, top - tip.offsetHeight - 8)}px`;
    };
  }

  return { svgElement, frame, tooltip, timeLabel, momentLabel };
})();
