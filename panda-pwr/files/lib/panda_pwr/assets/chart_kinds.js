// SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
// SPDX-License-Identifier: AGPL-3.0-or-later
// The two kinds of history chart, on the frame and tooltip of charts.js: a line of the average
// with a band from the lowest to the highest (series colour at 22%, edges at 45%), and columns
// for the energy used in each step. A gap in the rows (the Panda PWR was off or unreachable) is a
// gap in the line, never a straight line drawn across it, and so is a step whose quantity the
// firmware did not measure (null in the history, DragonPWR).
"use strict";

(function addingTheChartKinds(charts) {
  // Stronger than the 10% of 0.0.9: with the average taken over 15 minutes, a one-minute surge
  // (a bed heating up) shows only in the band, and at 10% it was hard to see
  // (Mauricio, 2026-11-27).
  const BAND_FILL_OPACITY = 0.22;
  const BAND_EDGE_OPACITY = 0.45;
  function stepRows(historyDocument) {
    return historyDocument.rows.map((row) => ({ row, at: Date.parse(row.time) / 1000 }));
  }

  function notMeasured(plot, text) {
    plot.textContent = "";
    const note = document.createElement("p");
    note.className = "note";
    note.textContent = text;
    plot.appendChild(note);
  }

  function runsWithoutGaps(points, stepSeconds) {
    return points.reduce((runs, point, index) => {
      const gap = index > 0 && point.at - points[index - 1].at > stepSeconds * 1.5;
      if (index === 0 || gap) {
        runs.push([]);
      }
      runs[runs.length - 1].push(point);
      return runs;
    }, []);
  }

  function pathThrough(points, xOf, yOf) {
    return points.map((point, index) => `${index ? "L" : "M"}${xOf(point)},${yOf(point)}`).join("");
  }

  function nearestIndex(points, xOf, pointerX) {
    return points.reduce((best, point, index) =>
      Math.abs(xOf(point) - pointerX) < Math.abs(xOf(points[best]) - pointerX) ? index : best, 0);
  }

  function followPointerAndKeys(drawn, points, describe) {
    const { svg, x, show, mark } = drawn;
    let focused = points.length - 1;
    function present(index) {
      focused = index;
      const place = mark(points[index]);
      show(describe(points[index]), place.left, place.top);
    }
    svg.addEventListener("pointermove", (event) => {
      const box = svg.getBoundingClientRect();
      present(nearestIndex(points, (point) => x(point.at), event.clientX - box.left));
    });
    svg.addEventListener("pointerleave", () => { mark(null); show(null); });
    svg.addEventListener("blur", () => { mark(null); show(null); });
    svg.addEventListener("focus", () => present(focused));
    svg.addEventListener("keydown", (event) => {
      const moves = { ArrowLeft: -1, ArrowRight: 1 };
      if (!(event.key in moves)) {
        return;
      }
      event.preventDefault();
      present(Math.max(0, Math.min(points.length - 1, focused + moves[event.key])));
    });
  }

  function bandPath(run, area, spreadOf) {
    const atX = (point) => area.x(point.at);
    const upper = pathThrough(run, atX, (point) => area.y(spreadOf(point).max));
    const lower = pathThrough([...run].reverse(), atX, (point) => area.y(spreadOf(point).min));
    return `${upper}${lower.replace(/^M/, "L")}Z`;
  }

  function hiddenMarks(area) {
    const crosshair = charts.svgElement("line", { y1: area.plotTop, y2: area.plotBottom,
      stroke: "var(--axis)", "stroke-width": 1, visibility: "hidden" }, area.svg);
    const dot = charts.svgElement("circle", { r: 4, fill: "var(--series-1)",
      stroke: "var(--surface)", "stroke-width": 2, visibility: "hidden" }, area.svg);
    return { crosshair, dot };
  }

  function lineChart(plot, historyDocument, options) {
    const spreadOf = (point) => point.row[options.quantity];
    const points = stepRows(historyDocument).filter((point) => spreadOf(point) !== null);
    if (!points.length) {
      notMeasured(plot, "Not measured by this Panda PWR's firmware in this period.");
      return;
    }
    const lowest = Math.min(...points.map((point) => spreadOf(point).min),
      options.fromZero ? 0 : Infinity);
    const highest = Math.max(...points.map((point) => spreadOf(point).max));
    const area = charts.frame(plot, historyDocument, lowest, highest, options.label);
    runsWithoutGaps(points, historyDocument.step_seconds).forEach((run) => {
      charts.svgElement("path", { d: bandPath(run, area, spreadOf), fill: "var(--series-1)",
        "fill-opacity": BAND_FILL_OPACITY, stroke: "var(--series-1)",
        "stroke-opacity": BAND_EDGE_OPACITY, "stroke-width": 1, "stroke-linejoin": "round" },
      area.svg);
      charts.svgElement("path", {
        d: pathThrough(run, (point) => area.x(point.at), (point) => area.y(spreadOf(point).avg)),
        fill: "none", stroke: "var(--series-1)", "stroke-width": 2,
        "stroke-linejoin": "round", "stroke-linecap": "round",
      }, area.svg);
    });
    const { crosshair, dot } = hiddenMarks(area);
    function mark(point) {
      const visibility = point ? "visible" : "hidden";
      crosshair.setAttribute("visibility", visibility);
      dot.setAttribute("visibility", visibility);
      if (!point) {
        return null;
      }
      const left = area.x(point.at);
      const top = area.y(spreadOf(point).avg);
      crosshair.setAttribute("x1", left);
      crosshair.setAttribute("x2", left);
      dot.setAttribute("cx", left);
      dot.setAttribute("cy", top);
      return { left, top };
    }
    const value = (number) => `${number.toFixed(options.decimals)} ${options.unit}`;
    const show = charts.tooltip(plot);
    followPointerAndKeys({ svg: area.svg, x: area.x, show, mark }, points, (point) => [
      value(spreadOf(point).avg),
      `lowest ${value(spreadOf(point).min)}, highest ${value(spreadOf(point).max)}`,
      charts.momentLabel(point.at),
    ]);
  }

  function columnPath(left, top, bottom, width) {
    // Columns too narrow to round (a week, step by step) are plain, so they do not shimmer.
    const radius = width < 4 ? 0 : Math.min(4, bottom - top, width / 2);
    return `M${left},${bottom}V${top + radius}Q${left},${top} ${left + radius},${top}` +
      `H${left + width - radius}Q${left + width},${top} ${left + width},${top + radius}` +
      `V${bottom}Z`;
  }

  function barChart(plot, historyDocument, options) {
    if (historyDocument[options.quantity] === null) {
      notMeasured(plot, "Not counted by this Panda PWR's firmware.");
      return;
    }
    const points = stepRows(historyDocument);
    const valueOf = (point) => point.row[options.quantity];
    const highest = Math.max(...points.map(valueOf), 0) || 0.001;
    const area = charts.frame(plot, historyDocument, 0, highest, options.label);
    const slot = area.x(area.first + historyDocument.step_seconds) - area.x(area.first);
    // A 2px gap between columns while there is room for one; touching columns past that.
    const barWidth = slot >= 4 ? Math.min(24, slot - 2) : Math.max(1, slot);
    points.filter((point) => valueOf(point) > 0).forEach((point) => {
      const left = area.x(point.at) + (slot - barWidth) / 2;
      charts.svgElement("path", { fill: "var(--series-1)", "shape-rendering": slot < 4 ? "crispEdges" : "auto",
        d: columnPath(left, area.y(valueOf(point)), area.y(0), barWidth) }, area.svg);
    });
    const halo = charts.svgElement("rect", { y: area.plotTop, height: area.plotBottom - area.plotTop,
      width: Math.max(slot, 2), fill: "var(--series-1)", "fill-opacity": 0.12,
      visibility: "hidden" }, area.svg);
    function mark(point) {
      halo.setAttribute("visibility", point ? "visible" : "hidden");
      if (!point) {
        return null;
      }
      halo.setAttribute("x", area.x(point.at));
      return { left: area.x(point.at) + slot / 2, top: area.y(valueOf(point) || 0) };
    }
    const show = charts.tooltip(plot);
    const centre = (at) => area.x(at) + slot / 2;
    followPointerAndKeys({ svg: area.svg, x: centre, show, mark }, points, (point) => [
      valueOf(point) === null ? "not counted" : `${valueOf(point).toFixed(options.decimals)} ${options.unit}`,
      charts.momentLabel(point.at),
    ]);
  }

  charts.lineChart = lineChart;
  charts.barChart = barChart;
})(window.PandaPwrCharts);
