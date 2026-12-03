/* Session-Detail: Status, Player, Speaker, Transkript, Auswertung, Verlauf. */
(function () {
  "use strict";
  const S = window.Smemo;
  const root = document.getElementById("session-root");
  if (!root) return;
  const sessionId = root.dataset.sessionId;
  const player = document.getElementById("audio-player");
  let pollTimer = null;
  let promptsLoaded = false;

  function seek(ms) {
    if (!player.src) return;
    player.currentTime = Math.max(0, ms / 1000);
    player.play().catch(function () { /* Autoplay kann blockiert sein */ });
    player.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function renderMeta(data) {
    const session = data.session;
    document.getElementById("session-title").textContent = session.title || "(ohne Titel)";
    const badge = document.getElementById("session-status");
    badge.className = S.badgeClass(session.status);
    badge.textContent = S.statusLabel(session.status);
    document.getElementById("session-meta").textContent = [
      "Dauer: " + S.formatDuration(session.duration_ms),
      "Quelle: " + (session.source === "capture" ? "Aufnahme (" + session.capture_source + ")" : "Upload"),
      "Sprechertrennung: " + (session.diarization_used ? "aktiv" : "inaktiv"),
      "Erstellt: " + (session.created_at || "").replace("T", " ").slice(0, 16),
    ].join(" · ");

    const stageLine = document.getElementById("stage-line");
    stageLine.textContent = session.stage_message || "";
    stageLine.classList.toggle("hidden", !session.stage_message);

    const errorLine = document.getElementById("error-line");
    errorLine.textContent = session.error || "";
    errorLine.classList.toggle("hidden", !session.error);

    const audioTrack = (data.tracks || []).find(function (track) { return track.has_wav; });
    if (audioTrack && !player.src) player.src = "/api/sessions/" + sessionId + "/audio";
    player.classList.toggle("hidden", !audioTrack);

    document.querySelectorAll("#export-bar a").forEach(function (link) {
      link.href = "/api/sessions/" + sessionId + "/export?format=" + link.dataset.format;
    });
    document.getElementById("segment-count").textContent = (data.segments || []).length + " Segmente";
  }

  function renderSpeakers(data) {
    const container = document.getElementById("speaker-list");
    container.replaceChildren();
    const clusters = data.clusters || [];
    if (!clusters.length) {
      container.appendChild(S.el("p", { class: "muted", text: "Keine Sprecher erkannt (Diarization inaktiv oder keine Profile)." }));
      return;
    }
    clusters.forEach(function (cluster) {
      const input = S.el("input", { type: "text", value: cluster.label || "", maxlength: "80" });
      const save = S.el("button", {
        class: "button ghost", type: "button", text: "Umbenennen",
        onclick: async function () {
          try {
            await S.jsonPost("/api/sessions/" + sessionId + "/speakers/" + cluster.id,
              { label: input.value.trim() || cluster.label }, "PATCH");
            S.toast("Sprecher umbenannt.", "ok");
            load();
          } catch (error) { S.toast(error.message, "error"); }
        },
      });
      const enroll = S.el("button", {
        class: "button ghost", type: "button", text: "Als Profil speichern",
        onclick: async function () {
          const name = window.prompt("Name für das Stimmprofil:", input.value || cluster.label || "Sprecher");
          if (!name) return;
          try {
            await S.jsonPost("/api/sessions/" + sessionId + "/speakers/" + cluster.id + "/enroll", { name: name });
            S.toast("Stimmprofil gespeichert.", "ok");
          } catch (error) { S.toast(error.message, "error"); }
        },
      });
      container.appendChild(S.el("div", { class: "speaker-card" },
        input, save, enroll,
        S.el("span", { class: "muted", text: S.formatDuration(cluster.duration_ms) + " · " + (cluster.segment_count || 0) + " Segmente" })
      ));
    });
  }

  function renderTranscript(data) {
    const container = document.getElementById("transcript");
    container.replaceChildren();
    const segments = data.segments || [];
    if (!segments.length) {
      container.appendChild(S.el("p", { class: "muted", text: "Noch kein Transkript vorhanden." }));
      return;
    }
    segments.forEach(function (segment) {
      const row = S.el("div", {
        class: "transcript-row" + (segment.is_partial ? " partial" : ""),
        role: "button",
        tabindex: "0",
      },
        S.el("span", { class: "transcript-time", text: S.formatTimestamp(segment.start_ms) }),
        S.el("span", { class: "transcript-speaker", text: segment.speaker_label || "…" }),
        S.el("span", { class: "transcript-text", text: segment.text })
      );
      row.addEventListener("click", function () { seek(segment.start_ms); });
      row.addEventListener("keydown", function (event) {
        if (event.key === "Enter") seek(segment.start_ms);
      });
      container.appendChild(row);
    });
  }

  function renderAnalyses(data) {
    const container = document.getElementById("analysis-list");
    container.replaceChildren();
    const analyses = (data.analyses || []).slice().reverse();
    if (!analyses.length) {
      container.appendChild(S.el("p", { class: "muted", text: "Noch keine Auswertung." }));
      return;
    }
    analyses.forEach(function (analysis) {
      const done = analysis.status === "completed";
      const header = S.el("header", {},
        S.el("strong", { text: analysis.title || analysis.template_key }),
        S.el("span", {
          class: done ? "badge badge-ok" : analysis.status === "failed" ? "badge badge-error" : "badge badge-warn",
          text: done ? "fertig" : analysis.status === "failed" ? "Fehler" : "läuft …",
        })
      );
      const card = S.el("div", { class: "analysis-card" }, header);
      if (done && analysis.content) card.appendChild(S.renderMarkdown(analysis.content));
      else if (analysis.error) card.appendChild(S.el("p", { class: "error-line", text: analysis.error }));
      card.appendChild(S.el("div", {
        class: "muted",
        text: "Modell: " + (analysis.model || "–") + " · " + S.formatDuration(analysis.duration_ms),
      }));
      container.appendChild(card);
    });
  }

  async function loadEvents() {
    try {
      const data = await S.api("/api/sessions/" + sessionId + "/events");
      const list = document.getElementById("event-list");
      list.replaceChildren();
      const events = data.events || [];
      if (!events.length) {
        list.appendChild(S.el("li", { class: "muted", text: "keine Ereignisse" }));
        return;
      }
      events.slice(0, 25).forEach(function (event) {
        const level = event.level === "error" ? "error" : event.level === "warning" ? "warn" : "";
        list.appendChild(S.el("li", { class: level },
          (event.created_at || "").replace("T", " ").slice(11, 19) + " – " + event.message));
      });
    } catch (error) { /* Verlauf ist optional */ }
  }

  async function loadPrompts() {
    if (promptsLoaded) return;
    try {
      const data = await S.api("/api/prompts");
      const select = document.getElementById("analysis-template");
      select.replaceChildren();
      (data.prompts || []).forEach(function (prompt) {
        const suffix = prompt.source === "custom" ? " (eigen)" : "";
        select.appendChild(S.el("option", { value: prompt.key, text: prompt.title + suffix }));
      });
      promptsLoaded = true;
    } catch (error) {
      document.getElementById("analysis-hint").textContent = "Templates konnten nicht geladen werden.";
    }
  }

  async function load() {
    if (pollTimer) { window.clearTimeout(pollTimer); pollTimer = null; }
    try {
      const data = await S.api("/api/sessions/" + sessionId);
      renderMeta(data);
      renderSpeakers(data);
      renderTranscript(data);
      renderAnalyses(data);
      loadEvents();
      const runningAnalysis = (data.analyses || []).some(function (item) { return item.status === "running"; });
      if (S.isActive(data.session.status) || runningAnalysis) pollTimer = window.setTimeout(load, 3000);
    } catch (error) {
      S.toast(error.message, "error");
      document.getElementById("transcript").replaceChildren(S.el("p", { class: "error-line", text: error.message }));
    }
  }

  document.getElementById("analysis-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const select = document.getElementById("analysis-template");
    const button = document.getElementById("analysis-button");
    if (!select.value) { S.toast("Kein Template verfügbar.", "error"); return; }
    button.disabled = true;
    try {
      await S.jsonPost("/api/sessions/" + sessionId + "/analyses", { template_key: select.value });
      S.toast("Auswertung gestartet.", "ok");
      load();
    } catch (error) {
      S.toast(error.message, "error");
    } finally {
      button.disabled = false;
    }
  });

  document.getElementById("reprocess-button").addEventListener("click", async function () {
    if (!window.confirm("Transkript verwerfen und neu verarbeiten?")) return;
    try {
      await S.api("/api/sessions/" + sessionId + "/reprocess", { method: "POST" });
      S.toast("Neuverarbeitung gestartet.", "ok");
      load();
    } catch (error) { S.toast(error.message, "error"); }
  });

  document.getElementById("delete-button").addEventListener("click", async function () {
    if (!window.confirm("Aufnahme inklusive Audio löschen?")) return;
    try {
      await S.api("/api/sessions/" + sessionId, { method: "DELETE" });
      window.location.href = "/";
    } catch (error) { S.toast(error.message, "error"); }
  });

  loadPrompts();
  load();
})();

