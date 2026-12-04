/* Konto (Passwort ändern) und Benutzerverwaltung für Admins. */
(function () {
  "use strict";
  const S = window.Smemo;
  const info = document.getElementById("account-info");
  const adminPanel = document.getElementById("admin-panel");
  const userList = document.getElementById("user-list");
  const userForm = document.getElementById("user-form");
  const userHint = document.getElementById("user-hint");
  let me = null;

  async function loadMe() {
    const status = await S.api("/api/auth/me");
    if (!status.authenticated) {
      window.location.href = "/login?next=/users";
      return;
    }
    me = status.user || {};
    const role = me.role === "admin" ? "Administrator" : "Benutzer";
    const last = me.last_login ? String(me.last_login).replace("T", " ").slice(0, 16) : "–";
    info.textContent = (me.username || "?") + " · " + role + " · letzte Anmeldung: " + last;
    if (me.role === "admin") {
      adminPanel.classList.remove("hidden");
      await loadUsers();
    }
  }

  document.getElementById("password-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const current = document.getElementById("current-password").value;
    const first = document.getElementById("new-password").value;
    const second = document.getElementById("new-password-2").value;
    if (!current || !first) { S.toast("Bitte alle Felder ausfüllen.", "error"); return; }
    if (first !== second) { S.toast("Die neuen Passwörter stimmen nicht überein.", "error"); return; }
    try {
      await S.jsonPost("/api/auth/password", {
        current_password: current,
        new_password: first,
      });
      S.toast("Passwort geändert – bitte neu anmelden.", "ok");
      window.setTimeout(function () { window.location.href = "/login"; }, 900);
    } catch (error) {
      S.toast(error.message, "error");
    }
  });

  async function loadUsers() {
    try {
      const data = await S.api("/api/users");
      renderUsers(data.users || []);
    } catch (error) {
      userList.replaceChildren(S.el("p", { class: "error-line", text: error.message }));
    }
  }

  function renderUsers(users) {
    userList.replaceChildren();
    if (!users.length) {
      userList.appendChild(S.el("p", { class: "muted", text: "Keine Benutzer." }));
      return;
    }
    const table = S.el("table");
    table.appendChild(S.el("thead", {}, S.el("tr", {},
      S.el("th", { text: "Benutzer" }),
      S.el("th", { text: "Rolle" }),
      S.el("th", { text: "Status" }),
      S.el("th", { text: "Letzte Anmeldung" }),
      S.el("th", { text: "" })
    )));
    const body = S.el("tbody");
    users.forEach(function (user) {
      const isSelf = me && user.id === me.id;
      const roleSelect = S.el("select", { class: "speaker-select" },
        S.el("option", { value: "user", text: "Benutzer" }),
        S.el("option", { value: "admin", text: "Administrator" }));
      roleSelect.value = user.role;
      roleSelect.addEventListener("change", function () {
        patch(user, { role: roleSelect.value });
      });
      const actions = S.el("div", { class: "row" },
        S.el("button", {
          class: "button ghost", type: "button",
          text: user.is_active ? "Deaktivieren" : "Aktivieren",
          onclick: function () { patch(user, { is_active: !user.is_active }); },
        }),
        S.el("button", {
          class: "button ghost", type: "button", text: "Passwort setzen",
          onclick: function () { resetPassword(user); },
        }),
        S.el("button", {
          class: "button danger", type: "button", text: "Löschen",
          disabled: isSelf ? "disabled" : null,
          onclick: function () { removeUser(user); },
        })
      );
      body.appendChild(S.el("tr", {},
        S.el("td", {}, S.el("strong", { text: user.username }),
          isSelf ? S.el("span", { class: "muted", text: " (du)" }) : null),
        S.el("td", {}, roleSelect),
        S.el("td", {}, S.el("span", {
          class: user.is_active ? "badge badge-ok" : "badge badge-error",
          text: user.is_active ? "aktiv" : "deaktiviert",
        })),
        S.el("td", { text: (user.last_login || "").replace("T", " ").slice(0, 16) || "–" }),
        S.el("td", {}, actions)
      ));
    });
    table.appendChild(body);
    userList.appendChild(table);
  }

  async function patch(user, payload) {
    try {
      await S.jsonPost("/api/users/" + user.id, payload, "PATCH");
      S.toast("Gespeichert.", "ok");
    } catch (error) {
      S.toast(error.message, "error");
    }
    await loadUsers();
  }

  async function resetPassword(user) {
    const password = window.prompt(
      "Neues Startpasswort für '" + user.username + "' (mindestens 10 Zeichen):"
    );
    if (!password) return;
    await patch(user, { password: password });
    S.toast("Passwort gesetzt – beim nächsten Login muss es geändert werden.", "ok");
  }

  async function removeUser(user) {
    if (!window.confirm("Benutzer '" + user.username + "' wirklich löschen?")) return;
    try {
      await S.api("/api/users/" + user.id, { method: "DELETE" });
      S.toast("Benutzer gelöscht.", "ok");
      await loadUsers();
    } catch (error) {
      S.toast(error.message, "error");
    }
  }

  userForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    const username = document.getElementById("new-username").value.trim();
    const password = document.getElementById("new-user-password").value;
    const role = document.getElementById("new-user-role").value;
    if (!username || !password) {
      userHint.textContent = "Benutzername und Startpasswort angeben.";
      return;
    }
    userHint.textContent = "";
    try {
      await S.jsonPost("/api/users", { username: username, password: password, role: role });
      S.toast("Benutzer angelegt.", "ok");
      userForm.reset();
      await loadUsers();
    } catch (error) {
      userHint.textContent = error.message;
    }
  });

  loadMe();
})();
