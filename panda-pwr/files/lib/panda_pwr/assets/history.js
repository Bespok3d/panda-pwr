// SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
// SPDX-License-Identifier: AGPL-3.0-or-later
// The history section: a period chosen with the buttons above everything it scopes, then the
// tiles, the charts and the table all drawn from one answer of `history?last=...&step=...`
// (relative, and ending now by the printer's clock). Fetched again every minute; while it loads,
// the last drawing stays, dimmed. Text goes in with textContent only.
"use strict";

(function followTheHistory(charts) {
  const REFRESH_MILLISECONDS = 60000;
  const section = document.getElementById("history");
  if (!section || !charts) {
    return;
  }
  const buttons = [...section.querySelectorAll(".periods button")];
  const message = document.getElementById("history-message");
  let chosen = buttons.find((button) => button.getAttribute("aria-pressed") === "true");
  let latest = null;

  function say(text) {
    message.textContent = text;
    message.hidden = !text;
  }

  function averagePower(historyDocument) {
    // Worked out by the service, from the Panda PWR's energy counter where it can be trusted.
    const watts = historyDocument.average_power_watts;
    return watts === null || watts === undefined ? "no value" : `${watts.toFixed(1)} W`;
  }

  function energyUnit(historyDocument) {
    // A V1's energy unit is assumed, not confirmed; it says so wherever energy is shown.
    return historyDocument.energy_unit_confirmed === false ? "kWh (unit not yet confirmed)" : "kWh";
  }

  function fixed(number, decimals, missing) {
    // A quantity the firmware did not measure is null in the history, never 0.
    return number === null || number === undefined ? missing : number.toFixed(decimals);
  }

  function highestPower(rows) {
    const highs = rows.filter((row) => row.power_watts !== null).map((row) => row.power_watts.max);
    return highs.length ? `${Math.max(...highs).toFixed(1)} W` : "not measured";
  }

  function drawTiles(historyDocument) {
    const used = historyDocument.energy_used_kwh;
    const tiles = [
      ["Energy used", used === null ? "not counted" : `${used.toFixed(3)} ${energyUnit(historyDocument)}`],
      ["Average power", averagePower(historyDocument)],
      ["Highest power", highestPower(historyDocument.rows)],
    ];
    const holder = document.getElementById("history-tiles");
    holder.textContent = "";
    tiles.forEach(([label, value]) => {
      const tile = document.createElement("div");
      tile.className = "tile";
      [["tile-label", label], ["tile-value", value]].forEach(([className, text]) => {
        const part = document.createElement("div");
        part.className = className;
        part.textContent = text;
        tile.appendChild(part);
      });
      holder.appendChild(tile);
    });
  }

  function drawCharts(historyDocument) {
    section.querySelectorAll("figure.chart").forEach((figure) => {
      const energy = figure.dataset.quantity === "energy_used_kwh";
      const options = {
        quantity: figure.dataset.quantity,
        unit: energy ? energyUnit(historyDocument) : figure.dataset.unit,
        decimals: Number(figure.dataset.decimals),
        fromZero: figure.dataset.fromZero === "true",
        label: figure.querySelector("figcaption").textContent,
      };
      const draw = figure.dataset.kind === "bars" ? charts.barChart : charts.lineChart;
      draw(figure.querySelector(".plot"), historyDocument, options);
    });
  }

  function drawTable(historyDocument) {
    const table = document.getElementById("history-table");
    table.textContent = "";
    const headings = ["Time", "Power, average (W)", "Power, highest (W)", "Voltage (V)",
      "Current (A)", `Energy used (${energyUnit(historyDocument)})`];
    const spread = (quantity, part) => (quantity === null ? null : quantity[part]);
    const rows = [headings, ...historyDocument.rows.map((row) => [
      charts.momentLabel(Date.parse(row.time) / 1000),
      fixed(spread(row.power_watts, "avg"), 1, "not measured"),
      fixed(spread(row.power_watts, "max"), 1, "not measured"),
      fixed(spread(row.voltage_volts, "avg"), 1, "not measured"),
      fixed(spread(row.current_amps, "avg"), 3, "not measured"),
      fixed(row.energy_used_kwh, 4, "not counted"),
    ])];
    rows.forEach((cells, index) => {
      const line = table.insertRow();
      cells.forEach((text) => {
        const cell = document.createElement(index === 0 ? "th" : "td");
        cell.textContent = text;
        line.appendChild(cell);
      });
    });
  }

  function draw(historyDocument) {
    section.querySelectorAll(".plot").forEach((plot) => { plot.textContent = ""; });
    if (!historyDocument.rows.length) {
      document.getElementById("history-tiles").textContent = "";
      document.getElementById("history-table").textContent = "";
      say("No readings were kept in this period yet. The first rows appear within a few minutes.");
      return;
    }
    say("");
    document.getElementById("energy-unit-note").hidden =
      historyDocument.energy_unit_confirmed !== false || historyDocument.energy_used_kwh === null;
    section.querySelectorAll(".average-hint").forEach((hint) => {
      hint.hidden = historyDocument.averages_from !== "energy counter";
    });
    drawTiles(historyDocument);
    drawCharts(historyDocument);
    drawTable(historyDocument);
  }

  async function load() {
    section.classList.add("refreshing");
    try {
      const query = `last=${chosen.dataset.period}&step=${chosen.dataset.step}`;
      const answer = await fetch(`history?${query}`, { cache: "no-store" });
      if (!answer.ok) {
        throw new Error(`the service answered ${answer.status}`);
      }
      latest = await answer.json();
      draw(latest);
    } catch (failure) {
      say("The history could not be loaded just now. Trying again in a minute.");
      console.warn("Panda PWR: the history could not be loaded:", failure);
    } finally {
      section.classList.remove("refreshing");
    }
  }

  buttons.forEach((button) => button.addEventListener("click", () => {
    buttons.forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
    chosen = button;
    load();
  }));
  let resizing = null;
  window.addEventListener("resize", () => {
    clearTimeout(resizing);
    resizing = setTimeout(() => latest && draw(latest), 200);
  });
  load();
  setInterval(load, REFRESH_MILLISECONDS);
})(window.PandaPwrCharts);
