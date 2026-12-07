/* Aufnahme-Seite: Client-Befehl anzeigen + laufende Capture-Sessions beobachten. */
(function () {
  "use strict";
  const S = window.Smemo;
  const commandArea = document.getElementById("client-command");
  const list = document.getElementById("capture-list");
  let timer = null;

  const origin = window.location.origin;
  commandArea.value = [
    "$env:SMEMO_TOKEN = '<dein Token>'",
    "python -m smemo_client record --source split --title \"Meeting\" --live --api " + origin,
  ].join("\n");

  document.getElementById("copy-command").addEventListener("click", async function () {
    try {
      await navigator.clipboard.writeText(commandArea.value);
      document.getElementById("copy-hint").textContent = "kopiert";
      window.setTimeout(function () { document.getElementById("copy-hint").textContent = ""; }, 3000);
    } catch (error) {
      commandArea.select();
      S.toast("Kopieren blockiert – Text ist markiert.", "error");
    }
  });

  function render(sessions) {
    list.replaceChildren();
    const active = sessions.filter(function (session) { return session.status === "capturing"; });
    if (!active.length) {
      list.appendChild(S.el("p", { class: "muted", text: "keine aktive Aufnahme" }));
      return;
    }
    const table = S.el("table");
    table.appendChild(S.el("thead", {}, S.el("tr", {},
      S.el("th", { text: "Titel" }),
      S.el("th", { text: "Quelle" }),
      S.el("th", { text: "Dauer" }),
      S.el("th", { text: "Live" }),
      S.el("th", { text: "" })
    )));
    const body = S.el("tbody");
    active.forEach(function (session) {
      body.appendChild(S.el("tr", {},
        S.el("td", {}, S.el("a", { href: "/sessions/" + session.id, text: session.title || "(ohne Titel)" })),
        S.el("td", { text: session.capture_source || "–" }),
        S.el("td", { text: S.formatDuration(session.duration_ms) }),
        S.el("td", { text: session.live ? "aktiv" : "aus" }),
        S.el("td", {}, S.el("a", { class: "button ghost", href: "/sessions/" + session.id, text: "Ansehen" }))
      ));
    });
    table.appendChild(body);
    list.appendChild(table);
  }

  async function load() {
    if (timer) { window.clearTimeout(timer); timer = null; }
    try {
      const data = await S.api("/api/sessions");
      const sessions = data.sessions || [];
      render(sessions);
      const active = sessions.some(function (session) { return session.status === "capturing"; });
      if (active) timer = window.setTimeout(load, 2500);
    } catch (error) {
      list.replaceChildren(S.el("p", { class: "error-line", text: error.message }));
    }
  }

  document.getElementById("capture-refresh").addEventListener("click", load);
  load();
})();
