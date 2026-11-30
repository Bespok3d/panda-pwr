// SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
// SPDX-License-Identifier: AGPL-3.0-or-later
// The High Security login form: sends the password once, shows the service's answer as text, and
// empties the field whatever happened. The password is never kept by the page.
"use strict";

(function sendTheHighSecurityLogin() {
  const form = document.getElementById("v2-login-form");
  const forget = document.getElementById("v2-login-forget");
  const message = document.getElementById("v2-login-message");
  if (!form || !message) {
    return;
  }

  async function post(target, body) {
    message.textContent = "Trying...";
    try {
      const answer = await fetch(target, {
        method: "POST",
        body,
        cache: "no-store",
        headers: { "X-Panda-PWR-Form": "1" },
      });
      const reply = await answer.json();
      message.textContent = reply.message || reply.problem || `Answered ${answer.status}.`;
      if (answer.ok) {
        setTimeout(() => window.location.reload(), 1500);
      }
    } catch (failure) {
      message.textContent = "The plugin did not answer. Nothing was changed.";
      console.warn("Panda PWR: the login form could not be sent:", failure);
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const body = new URLSearchParams(new FormData(form));
    form.reset();
    post("v2-login", body);
  });

  if (forget) {
    forget.addEventListener("click", () => {
      post("v2-login/forget", new URLSearchParams());
    });
  }
})();
