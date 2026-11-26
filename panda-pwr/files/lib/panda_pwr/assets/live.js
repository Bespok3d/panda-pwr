// SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
// SPDX-License-Identifier: AGPL-3.0-or-later
// The live part of the page, fetched again every few seconds from `live` (relative: nginx serves
// this page under /panda-pwr/). The fragment is rendered and escaped by the service, the same code
// that renders the first page, so nothing here builds HTML from data.
"use strict";

(function followTheLiveReadings() {
  const REFRESH_MILLISECONDS = 5000;
  const live = document.getElementById("live");
  if (!live) {
    return;
  }

  async function refreshTheLiveReadings() {
    try {
      const answer = await fetch("live", { cache: "no-store" });
      if (!answer.ok) {
        throw new Error(`the service answered ${answer.status}`);
      }
      live.innerHTML = await answer.text();
      live.style.opacity = "";
    } catch (failure) {
      // The last readings stay on screen, dimmed, until the service answers again.
      live.style.opacity = "0.6";
      console.warn("Panda PWR: the live readings could not be refreshed:", failure);
    }
  }

  setInterval(refreshTheLiveReadings, REFRESH_MILLISECONDS);
})();
