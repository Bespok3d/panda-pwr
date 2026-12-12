// SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
// SPDX-License-Identifier: AGPL-3.0-or-later
// The power-off section: Cancel, sent with the page's own header, and the recorded times shown in
// the browser's time zone. The section is replaced every few seconds by live.js, so the click is
// listened for on the document, and the times are redrawn after each refresh.
"use strict";

(function followThePowerOff() {
  function localTimes() {
    document.querySelectorAll("#power-off time[datetime]").forEach((element) => {
      const when = new Date(element.getAttribute("datetime"));
      const shown = Number.isNaN(when.getTime()) ? null : when.toLocaleString();
      // Only on a change: the observer below would otherwise call this again for its own edit.
      if (shown && element.textContent !== shown) {
        element.textContent = shown;
      }
    });
  }

  async function cancel(button) {
    const message = document.getElementById("power-off-message");
    button.disabled = true;
    if (message) {
      message.textContent = "Cancelling...";
    }
    try {
      const answer = await fetch("after-print/cancel", {
        method: "POST",
        cache: "no-store",
        headers: { "X-Panda-PWR-Form": "1" },
      });
      const reply = await answer.json();
      const said = reply.message || reply.problem || `Answered ${answer.status}.`;
      const shown = document.getElementById("power-off-message");
      if (shown) {
        shown.textContent = said;
      }
    } catch (failure) {
      console.warn("Panda PWR: the cancel could not be sent:", failure);
      const shown = document.getElementById("power-off-message");
      if (shown) {
        shown.textContent = "The plugin did not answer. The power-off may still go ahead.";
      }
    }
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("#power-off-cancel");
    if (button) {
      cancel(button);
    }
  });

  localTimes();
  new MutationObserver(localTimes).observe(document.getElementById("live") || document.body, {
    childList: true,
    subtree: true,
  });
})();
