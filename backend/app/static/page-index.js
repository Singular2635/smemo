/* Übersicht: Upload + Session-Liste. */
(function () {
  "use strict";
  const S = window.Smemo;
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("file-input");
  const fileLabel = document.getElementById("file-label");
  const form = document.getElementById("upload-form");
  const uploadButton = document.getElementById("upload-button");
  const tableWrap = document.getElementById("session-table");
  const activeTable = document.getElementById("active-sessions");
  let pollTimer = null;

  function setFile(file) {
    if (!file) return;
    fileLabel.textContent = file.name + " (" + Math.round(file.size / 1024) + " kB)";
  }

  dropzone.addEventListener("click", function () { fileInput.click(); });
  dropzone.addEventListener("keydown", function (event) {
    if (event.key === "Enter" || event.key === " ") { event.preventDefault(); fileInput.click(); }
  });
  ["dragenter", "dragover"].forEach(function (name) {
    dropzone.addEventListener(name, function (event) {
      event.preventDefault();
      dropzone.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach(function (name) {
    dropzone.addEventListener(name, function (event) {
      event.preventDefault();
      dropzone.classList.remove("dragover");
    });
  });
  dropzone.addEventListener("drop", function (event) {
    const files = event.dataTransfer && event.dataTransfer.files;
    if (files && files.length) { fileInput.files = files; setFile(files[0]); }
  });
  fileInput.addEventListener("change", function () {
    setFile(fileInput.files && fileInput.files[0]);
  });

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    const file = fileInput.files && fileInput.files[0];
    if (!file) { S.toast("Bitte zuerst eine Audiodatei wählen.", "error"); return; }
    const data = new FormData();
    data.append("file", file);
    data.append("title", document.getElementById("title-input").value);
    data.append("language", document.getElementById("language-input").value);
    data.append("auto_analyze", document.getElementById("auto-analyze-input").checked ? "true" : "false");
    data.append("speakers", String(Math.max(0, Number(document.getElementById("speakers-input").value || 0) || 0)));
    uploadButton.disabled = true;
    uploadButton.textContent = "Lädt hoch …";
    try {
      const detail = await S.api("/api/sessions", { method: "POST", body: data });
      S.toast("Upload erfolgreich – Verarbeitung läuft.", "ok");
      window.location.href = "/sessions/" + detail.session.id;
    } catch (error) {
      S.toast(error.message, "error");
      uploadButton.disabled = false;
      uploadButton.textContent = "Hochladen & transkribieren";
    }
  });

  function statusCell(session) {
    const cell = S.el("td", {},
      S.el("span", { class: S.badgeClass(session.status), text: S.statusLabel(session.status) })
    );
    if (S.isActive(session.status)) {
      const percent = Number(session.progress || 0);
      const fill = S.el("div", { class: "mini-fill" });
      fill.style.width = Math.max(3, Math.min(100, percent)) + "%";
      cell.appendChild(S.el("div", { class: "mini-progress" }, fill));
      cell.appendChild(S.el("div", {
        class: "muted",
        text: (session.stage_message || "läuft …") + " · " + percent + " %",
      }));
    }
    return cell;
  }

  function renderSessions(sessions) {
    tableWrap.replaceChildren();
    if (!sessions.length) {
      tableWrap.appendChild(S.el("p", { class: "muted", text: "Noch keine Aufnahmen vorhanden." }));
      return;
    }
    const table = S.el("table");
    table.appendChild(S.el("thead", {}, S.el("tr", {},
      S.el("th", { text: "Titel" }),
      S.el("th", { text: "Status" }),
      S.el("th", { text: "Dauer" }),
      S.el("th", { text: "Segmente" }),
      S.el("th", { text: "Erstellt" }),
      S.el("th", { text: "" })
    )));
    const body = S.el("tbody");
    sessions.forEach(function (session) {
      const link = S.el("a", { href: "/sessions/" + session.id, text: session.title || "(ohne Titel)" });
      const actions = S.el("div", { class: "row" },
        S.el("a", { class: "button ghost", href: "/sessions/" + session.id, text: "Öffnen" }),
        S.el("button", {
          class: "button danger",
          type: "button",
          text: "Löschen",
          onclick: async function () {
            if (!window.confirm("Aufnahme inklusive Audio löschen?")) return;
            try {
              await S.api("/api/sessions/" + session.id, { method: "DELETE" });
              S.toast("Aufnahme gelöscht.", "ok");
              load();
            } catch (error) { S.toast(error.message, "error"); }
          },
        })
      );
      body.appendChild(S.el("tr", {},
        S.el("td", {}, link, session.error ? S.el("div", { class: "error-line", text: session.error }) : null),
        statusCell(session),
        S.el("td", { text: S.formatDuration(session.duration_ms) }),
        S.el("td", { text: String(session.segment_count || 0) }),
        S.el("td", { text: (session.created_at || "").replace("T", " ").slice(0, 16) }),
        S.el("td", {}, actions)
      ));
    });
    table.appendChild(body);
    tableWrap.appendChild(table);
  }

  // Laufende Aufnahmen (vom nativen Client) – auf der Übersicht sichtbar.
  function renderActive(sessions) {
    const counter = document.getElementById("active-count");
    const active = sessions.filter(function (session) { return session.status === "capturing"; });
    if (counter) counter.textContent = active.length ? active.length + " läuft" : "";
    if (!activeTable) return;
    activeTable.replaceChildren();
    if (!active.length) {
      activeTable.appendChild(S.el("p", { class: "muted", text: "keine aktive Aufnahme" }));
      return;
    }
    const table = S.el("table");
    table.appendChild(S.el("thead", {}, S.el("tr", {},
      S.el("th", { text: "Titel" }),
      S.el("th", { text: "Quelle" }),
      S.el("th", { text: "Dauer" }),
      S.el("th", { text: "Live-Vorschau" }),
      S.el("th", { text: "" })
    )));
    const body = S.el("tbody");
    active.forEach(function (session) {
      body.appendChild(S.el("tr", {},
        S.el("td", {}, S.el("a", {
          href: "/sessions/" + session.id,
          text: session.title || "(ohne Titel)",
        })),
        S.el("td", { text: session.capture_source || "–" }),
        S.el("td", { text: S.formatDuration(session.duration_ms) }),
        S.el("td", { text: session.live ? "aktiv" : "aus" }),
        S.el("td", {}, S.el("a", {
          class: "button ghost",
          href: "/sessions/" + session.id,
          text: "Ansehen",
        }))
      ));
    });
    table.appendChild(body);
    activeTable.appendChild(table);
  }

  async function load() {
    try {
      const data = await S.api("/api/sessions");
      const sessions = data.sessions || [];
      renderActive(sessions);
      renderSessions(sessions);
      const active = sessions.some(function (session) { return S.isActive(session.status); });
      if (pollTimer) { window.clearTimeout(pollTimer); pollTimer = null; }
      if (active) pollTimer = window.setTimeout(load, 1500);
    } catch (error) {
      tableWrap.replaceChildren(S.el("p", { class: "error-line", text: error.message }));
      if (activeTable) {
        activeTable.replaceChildren(S.el("p", { class: "error-line", text: error.message }));
      }
    }
  }

  document.getElementById("refresh-button").addEventListener("click", load);
  load();
})();
