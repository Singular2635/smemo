/* Session-Detail: Status, Player, Speaker, Transkript, Auswertung, Verlauf. */
(function () {
  "use strict";
  const S = window.Smemo;
  const root = document.getElementById("session-root");
  if (!root) return;
  const sessionId = root.dataset.sessionId;
  const player = document.getElementById("audio-player");
  const trackSelect = document.getElementById("audio-track");
  const speakerInput = document.getElementById("speaker-hint");
  let pollTimer = null;
  let promptsLoaded = false;
  let playingUntil = null;
  let playingRow = null;
  let currentSource = "";

  const ROLE_LABELS = {
    microphone: "Mikrofon (ich)",
    system: "System (andere)",
    mixed: "Mix-Spur",
    upload: "Datei",
  };

  function roleLabel(role) {
    return ROLE_LABELS[role] || (role || "Spur");
  }

  function playAt(seconds) {
    function start() {
      player.currentTime = Math.max(0, seconds);
      player.play().catch(function () { S.toast("Wiedergabe blockiert – bitte Player nutzen.", "error"); });
    }
    if (player.readyState >= 1) start();
    else player.addEventListener("loadedmetadata", start, { once: true });
  }

  function seek(ms) {
    if (!currentSource) return;
    playingUntil = null;
    highlightPlaying();
    playAt(ms / 1000);
  }

  function setSource(value) {
    if (!value || value === currentSource) return;
    currentSource = value;
    player.src = "/api/sessions/" + sessionId + "/audio?track=" + encodeURIComponent(value);
  }

  function stopPlayback() {
    if (!player.paused) player.pause();
    playingUntil = null;
    highlightPlaying();
  }

  function isPlayingRow(row) {
    return Boolean(row) && row === playingRow && playingUntil !== null;
  }

  function speakerHintValue() {
    const raw = Number(speakerInput ? speakerInput.value : 0);
    if (!Number.isFinite(raw) || raw <= 0) return 0;
    return Math.min(20, Math.round(raw));
  }

  function playRange(startMs, endMs, row, trackId) {
    if (!currentSource) { S.toast("Keine Audiodatei vorhanden.", "error"); return; }
    // Zweiter Klick auf denselben Abschnitt stoppt die Wiedergabe.
    if (isPlayingRow(row)) { stopPlayback(); return; }
    // Mix bleibt Mix (beide Stimmen), sonst auf die Spur des Abschnitts wechseln.
    if (trackId && currentSource !== "mix" && trackId !== currentSource) {
      if (trackSelect) trackSelect.value = trackId;
      setSource(trackId);
    }
    playingUntil = Math.max(startMs / 1000 + 0.2, endMs / 1000);
    if (playingRow) playingRow.classList.remove("playing");
    playingRow = row || null;
    highlightPlaying();
    playAt(startMs / 1000);
  }

  function highlightPlaying() {
    document.querySelectorAll("#transcript .transcript-row").forEach(function (row) {
      const active = Boolean(playingUntil) && row === playingRow;
      row.classList.toggle("playing", active);
      const button = row.querySelector(".play-button");
      if (button) {
        button.textContent = active ? "■" : "▶";
        button.title = active ? "Abschnitt stoppen" : "Abschnitt abspielen";
        button.classList.toggle("is-playing", active);
      }
    });
    if (!playingUntil && playingRow) {
      playingRow.classList.remove("playing");
      playingRow = null;
    }
  }

  player.addEventListener("timeupdate", function () {
    if (playingUntil !== null && player.currentTime >= playingUntil) {
      playingUntil = null;
      player.pause();
      highlightPlaying();
    }
  });
  player.addEventListener("pause", function () {
    if (playingUntil !== null) {
      playingUntil = null;
      highlightPlaying();
    }
  });
  player.addEventListener("ended", stopPlayback);

  function renderTrackSelect(data) {
    const tracks = (data.tracks || []).filter(function (track) { return track.has_wav; });
    const previous = trackSelect.value || currentSource;
    const options = [];
    if (tracks.length > 1) options.push({ value: "mix", text: "Alle Spuren (Mix)" });
    tracks.forEach(function (track) {
      options.push({ value: track.id, text: roleLabel(track.role) });
    });
    trackSelect.replaceChildren();
    options.forEach(function (option) {
      trackSelect.appendChild(S.el("option", { value: option.value, text: option.text }));
    });
    trackSelect.disabled = options.length <= 1;
    const fallback = tracks.length > 1 ? "mix" : (tracks[0] ? tracks[0].id : "");
    const wanted = options.some(function (item) { return item.value === previous; })
      ? previous
      : fallback;
    if (wanted) trackSelect.value = wanted;
    if (wanted && wanted !== currentSource) setSource(wanted);
    player.classList.toggle("hidden", !tracks.length);
  }

  trackSelect.addEventListener("change", function () {
    stopPlayback();
    setSource(trackSelect.value);
  });

  function describeLanguage(session, report) {
    const info = report || {};
    const detected = session.detected_language || info.resolved || "";
    if (!detected) {
      const requested = session.language || "";
      return requested ? requested.toUpperCase() : "automatisch";
    }
    let text = info.label || detected.toUpperCase();
    if (info.dialect && info.dialect.swiss) text += " (Mundart erkannt)";
    const top = (info.languages || [])
      .slice(0, 3)
      .map(function (item) {
        const share = Math.round((item.probability || 0) * 100);
        return item.label + (share ? " " + share + "%" : "");
      });
    if (top.length) text += " – " + top.join(", ");
    return text;
  }

  function renderMeta(data) {
    const session = data.session;
    document.getElementById("session-title").textContent = session.title || "(ohne Titel)";
    const badge = document.getElementById("session-status");
    badge.className = S.badgeClass(session.status);
    badge.textContent = S.statusLabel(session.status);
    document.getElementById("session-meta").textContent = [
      "Dauer: " + S.formatDuration(session.duration_ms),
      "Sprache: " + describeLanguage(session, data.language_report),
      "Quelle: " + (session.source === "capture" ? "Aufnahme (" + session.capture_source + ")" : "Upload"),
      "Sprechertrennung: " + (session.diarization_used ? "aktiv" : "inaktiv"),
      "Sprecher-Vorgabe: " + (session.speaker_count ? session.speaker_count : "automatisch"),
      "Erstellt: " + (session.created_at || "").replace("T", " ").slice(0, 16),
    ].join(" · ");

    // Vorgabe nur setzen, wenn der Nutzer gerade nicht tippt.
    if (speakerInput && document.activeElement !== speakerInput) {
      speakerInput.value = session.speaker_count ? String(session.speaker_count) : "";
    }

    const stageLine = document.getElementById("stage-line");
    if (stageLine) {
      stageLine.textContent = session.stage_message || "";
      stageLine.classList.toggle("hidden", !session.stage_message);
    }

    const errorLine = document.getElementById("error-line");
    errorLine.textContent = session.error || "";
    errorLine.classList.toggle("hidden", !session.error);
    renderProgress(data);
    renderTrackSelect(data);

    document.querySelectorAll("#export-bar a").forEach(function (link) {
      link.href = "/api/sessions/" + sessionId + "/export?format=" + link.dataset.format;
    });
    document.getElementById("segment-count").textContent = (data.segments || []).length + " Segmente";
  }

  const STAGE_ORDER = ["preparing", "transcribing", "diarizing", "analyzing", "completed"];

  function renderProgress(data) {
    const session = data.session;
    const analyses = data.analyses || [];
    const runningAnalysis = analyses.filter(function (item) {
      return item.status === "running";
    }).slice(-1)[0];
    const panel = document.getElementById("progress-panel");
    if (!panel) return;

    const status = session.status;
    const busyStatuses = ["uploaded", "queued", "preparing", "transcribing", "diarizing", "capturing"];
    const active = busyStatuses.indexOf(status) !== -1 || Boolean(runningAnalysis);
    if (!active) {
      panel.classList.add("hidden");
      return;
    }
    panel.classList.remove("hidden");

    const progress = Number(session.progress || 0);
    const fill = document.getElementById("progress-fill");
    const bar = document.getElementById("progress-bar");
    const percent = document.getElementById("progress-percent");
    const title = document.getElementById("progress-title");
    const detail = document.getElementById("progress-detail");

    let step = "preparing";
    let headline = "Verarbeitung läuft …";
    let subline = session.stage_message || "";

    if (status === "capturing") {
      step = "transcribing";
      headline = "Aufnahme läuft …";
      subline = "Audio wird live übertragen – Abschnitte erscheinen automatisch.";
    } else if (status === "uploaded" || status === "queued") {
      step = "preparing";
      headline = "In Warteschlange …";
    } else if (status === "preparing") {
      step = "preparing";
      headline = "Audio wird vorbereitet …";
    } else if (status === "transcribing") {
      step = "transcribing";
      headline = "Transkription läuft …";
      subline = subline || "Audio: " + S.formatDuration(session.duration_ms);
    } else if (status === "diarizing") {
      step = "diarizing";
      headline = "Sprecher werden erkannt …";
      subline = subline || "Stimmen werden gruppiert und Profilen zugeordnet.";
    } else if (status === "completed" && runningAnalysis) {
      step = "analyzing";
      headline = "KI-Auswertung läuft …";
      subline = runningAnalysis.title || runningAnalysis.template_key || "";
    }

    title.textContent = headline;
    detail.textContent = subline;
    percent.textContent = step === "analyzing" ? "…" : progress + " %";

    if (step === "analyzing" || status === "capturing") {
      bar.classList.add("indeterminate");
      fill.style.width = "100%";
    } else {
      bar.classList.remove("indeterminate");
      fill.style.width = Math.max(2, Math.min(100, progress)) + "%";
    }

    const currentIndex = STAGE_ORDER.indexOf(step);
    const allDone = status === "completed" && !runningAnalysis;
    document.querySelectorAll("#progress-steps li").forEach(function (item) {
      const index = STAGE_ORDER.indexOf(item.dataset.step);
      item.classList.toggle("done", allDone || index < currentIndex);
      item.classList.toggle("active", !allDone && index === currentIndex);
    });
  }

  function speakerIndex(data) {
    // Cluster werden je Person (cluster_key) gruppiert: eine Zeile pro Spur.
    const byKey = new Map();
    (data.clusters || []).forEach(function (cluster) {
      const entry = byKey.get(cluster.cluster_key) || {
        key: cluster.cluster_key,
        label: cluster.label,
        clusterId: cluster.id,
        profileId: cluster.profile_id,
        duration: 0,
        segments: 0,
        hasEmbedding: false,
        tracks: 0,
      };
      entry.duration += cluster.duration_ms || 0;
      entry.segments += cluster.segment_count || 0;
      entry.tracks += 1;
      entry.hasEmbedding = entry.hasEmbedding || Boolean(cluster.embedding_path);
      byKey.set(cluster.cluster_key, entry);
    });
    return Array.from(byKey.values());
  }

  function renderSpeakers(data) {
    const container = document.getElementById("speaker-list");
    container.replaceChildren();
    const speakers = speakerIndex(data);
    if (!speakers.length) {
      container.appendChild(S.el("p", { class: "muted", text: "Keine Sprecher erkannt (Diarization inaktiv oder keine Profile)." }));
      return;
    }
    speakers.forEach(function (speaker) {
      const input = S.el("input", { type: "text", value: speaker.label || "", maxlength: "80" });
      const remember = S.el("input", { type: "checkbox" });
      remember.checked = Boolean(speaker.hasEmbedding) || Boolean(speaker.profileId);

      const save = S.el("button", {
        class: "button primary", type: "button", text: "Name speichern",
        onclick: async function () {
          const name = input.value.trim();
          if (!name) { S.toast("Bitte einen Namen eingeben.", "error"); return; }
          try {
            await S.jsonPost("/api/sessions/" + sessionId + "/speakers/" + speaker.clusterId,
              { label: name, remember: remember.checked }, "PATCH");
            S.toast(remember.checked
              ? "Name gespeichert – Stimme wird künftig erkannt."
              : "Name gespeichert.", "ok");
            load();
          } catch (error) { S.toast(error.message, "error"); }
        },
      });

      const others = speakers.filter(function (item) { return item.key !== speaker.key; });
      const mergeSelect = S.el("select", { class: "speaker-select" });
      others.forEach(function (other) {
        mergeSelect.appendChild(S.el("option", { value: other.clusterId, text: "… " + other.label }));
      });
      const mergeButton = S.el("button", {
        class: "button ghost", type: "button", text: "Zusammenführen",
        disabled: others.length ? null : "disabled",
        onclick: async function () {
          if (!mergeSelect.value) return;
          try {
            await S.jsonPost("/api/sessions/" + sessionId + "/speakers/merge",
              { source_cluster_id: speaker.clusterId, target_cluster_id: mergeSelect.value });
            S.toast("Sprecher zusammengeführt.", "ok");
            load();
          } catch (error) { S.toast(error.message, "error"); }
        },
      });

      container.appendChild(S.el("div", { class: "speaker-card" },
        input,
        S.el("label", { class: "inline-check" }, remember, S.el("span", { text: "Stimme merken" })),
        save,
        mergeSelect,
        mergeButton,
        S.el("span", {
          class: "muted",
          text: S.formatDuration(speaker.duration) + " · " + speaker.segments + " Segmente"
            + (speaker.tracks > 1 ? " · " + speaker.tracks + " Spuren" : "")
            + (speaker.profileId ? " · Profil verknüpft" : ""),
        })
      ));
    });
  }

  function renderTranscript(data) {
    const container = document.getElementById("transcript");
    container.replaceChildren();
    const segments = data.segments || [];
    const speakers = speakerIndex(data);
    if (!segments.length) {
      container.appendChild(S.el("p", { class: "muted", text: "Noch kein Transkript vorhanden." }));
      return;
    }
    segments.forEach(function (segment) {
      const row = S.el("div", {
        class: "transcript-row" + (segment.is_partial ? " partial" : ""),
        dataset: { segmentId: String(segment.id) },
      });

      // Abschnitt direkt abhören: springt zum Start, stoppt am Segmentende;
      // erneuter Klick auf denselben Abschnitt hält die Wiedergabe an.
      const playButton = S.el("button", {
        class: "play-button", type: "button", title: "Abschnitt abspielen",
        text: "▶",
        onclick: function () {
          playRange(segment.start_ms, segment.end_ms, row, segment.track_id);
        },
      });

      const time = S.el("button", {
        class: "transcript-time", type: "button", title: "Ab hier abspielen",
        text: S.formatTimestamp(segment.start_ms),
        onclick: function () { seek(segment.start_ms); },
      });

      // Sprecher pro Abschnitt korrigieren (falls jemand anderes gesprochen hat).
      const select = S.el("select", { class: "speaker-select", title: "Sprecher dieses Abschnitts" });
      speakers.forEach(function (speaker) {
        const option = S.el("option", { value: speaker.clusterId, text: speaker.label });
        if (speaker.key === segment.speaker_key) option.selected = true;
        select.appendChild(option);
      });
      if (!select.value) {
        select.insertBefore(
          S.el("option", { value: "", text: segment.speaker_label || "…" }),
          select.firstChild
        );
        select.value = "";
      }
      select.addEventListener("change", async function () {
        if (!select.value) return;
        try {
          await S.jsonPost("/api/sessions/" + sessionId + "/segments/" + segment.id,
            { cluster_id: select.value }, "PATCH");
          S.toast("Abschnitt neu zugeordnet.", "ok");
          load();
        } catch (error) { S.toast(error.message, "error"); }
      });

      row.append(playButton, time, select, S.el("span", { class: "transcript-text", text: segment.text }));
      container.appendChild(row);
    });
    highlightPlaying();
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
        text: "Provider: " + (analysis.provider || "–")
          + " · Modell: " + (analysis.model || "–")
          + " · " + S.formatDuration(analysis.duration_ms),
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

  let promptTemplates = [];
  let providers = [];

  async function loadProviders() {
    const providerSelect = document.getElementById("analysis-provider");
    try {
      const data = await S.api("/api/llm/providers");
      providers = data.providers || [];
      providerSelect.replaceChildren();
      providers.forEach(function (provider) {
        providerSelect.appendChild(S.el("option", {
          value: provider.name,
          text: provider.name + " (" + provider.type + ")"
            + (provider.available ? "" : " – offline"),
        }));
      });
      if (data.default_provider) providerSelect.value = data.default_provider;
      await loadModels(providerSelect.value);
    } catch (error) {
      providerSelect.replaceChildren(S.el("option", { value: "", text: "kein Provider" }));
      document.getElementById("analysis-hint").textContent =
        "LLM-Provider konnten nicht geladen werden: " + error.message;
    }
  }

  async function loadModels(providerName) {
    const modelSelect = document.getElementById("analysis-model");
    modelSelect.replaceChildren();
    const provider = providers.find(function (item) { return item.name === providerName; });
    const models = (provider && provider.models) || [];
    models.forEach(function (model) {
      modelSelect.appendChild(S.el("option", {
        value: model.id,
        text: model.id + (model.strength && model.strength !== "unbekannt" ? " · " + model.strength : ""),
      }));
    });
    const fallback = provider && provider.default_model;
    if (fallback && !models.some(function (item) { return item.id === fallback; })) {
      modelSelect.appendChild(S.el("option", { value: fallback, text: fallback + " (Standard)" }));
    }
    if (fallback) modelSelect.value = fallback;
  }

  async function loadPrompts() {
    if (promptsLoaded) return;
    try {
      const data = await S.api("/api/prompts");
      const select = document.getElementById("analysis-template");
      select.replaceChildren();
      promptTemplates = data.prompts || [];
      promptTemplates.forEach(function (prompt) {
        const suffix = prompt.source === "custom" ? " (eigen)" : "";
        select.appendChild(S.el("option", { value: prompt.key, text: prompt.title + suffix }));
      });
      select.addEventListener("change", async function () {
        const template = promptTemplates.find(function (item) { return item.key === select.value; });
        if (!template) return;
        if (template.provider) {
          const providerSelect = document.getElementById("analysis-provider");
          if (providers.some(function (item) { return item.name === template.provider; })) {
            providerSelect.value = template.provider;
            await loadModels(template.provider);
          }
        }
        if (template.model) {
          const modelSelect = document.getElementById("analysis-model");
          if (!Array.from(modelSelect.options).some(function (item) { return item.value === template.model; })) {
            modelSelect.appendChild(S.el("option", {
              value: template.model,
              text: template.model + " (Template)",
            }));
          }
          modelSelect.value = template.model;
        }
        const categories = template.categories || [];
        document.getElementById("analysis-hint").textContent = categories.length
          ? "Kategorien: " + categories.join(", ")
          : "";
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
      if (S.isActive(data.session.status) || runningAnalysis) pollTimer = window.setTimeout(load, 1500);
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
      await S.jsonPost("/api/sessions/" + sessionId + "/analyses", {
        template_key: select.value,
        provider: document.getElementById("analysis-provider").value || null,
        model: document.getElementById("analysis-model").value || null,
      });
      S.toast("Auswertung gestartet.", "ok");
      load();
    } catch (error) {
      S.toast(error.message, "error");
    } finally {
      button.disabled = false;
    }
  });

  document.getElementById("reprocess-button").addEventListener("click", async function () {
    const speakers = speakerHintValue();
    const question = speakers > 0
      ? "Mit Vorgabe " + speakers + " Sprecher neu verarbeiten (Transkript wird verworfen)?"
      : "Automatisch neu verarbeiten (Transkript wird verworfen)?";
    if (!window.confirm(question)) return;
    try {
      await S.jsonPost("/api/sessions/" + sessionId + "/reprocess", { speakers: speakers });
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

  loadProviders();
  loadPrompts();
  load();
})();

