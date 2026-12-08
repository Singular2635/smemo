"""Dialog des Setup-Assistenten: Voraussetzungen, Netzwerk/TLS, Modelle, Datenbank."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any, Callable

from . import hardware
from .database import (
    DRIVER_HINTS,
    ENGINE_LABELS,
    ENGINES,
    SERVER_ENGINES,
    DatabaseSettings,
    check_connection,
    create_database,
    default_port,
    driver_available,
)
from .wizard import (
    DEFAULT_LAN_HOST,
    DEFAULT_PFX_PASSWORD,
    DEFAULT_TLS_PORT,
    LanSettings,
    WizardResult,
    apply_database_settings,
    apply_lan_settings,
    apply_model_values,
    parse_ip_list,
    validate_hostname,
)

PASSWORD_MASK = "\u2022"
DRIVER_TARGET_THIS = "Dieses Python (Test/Anlegen)"
DRIVER_TARGET_BACKEND = "Backend-Umgebung (.venv, Betrieb)"


class SetupWizardDialog(tk.Toplevel):
    """Führt durch Einrichtung, Netzwerk/TLS, Modellwahl und Datenbank."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        colors: dict[str, str],
        actions: Any,
        run_action: Callable[[str, Callable[[], Any]], None],
        on_saved: Callable[[WizardResult], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.colors = colors
        self.actions = actions
        self.run_action = run_action
        self.on_saved = on_saved
        self.result: WizardResult | None = None
        self._lan_entries: list[ttk.Entry] = []
        self._model_choices: list[tuple[str, dict[str, object]]] = []
        self._model_recommendation: hardware.ModelRecommendation | None = None
        self._model_var = tk.StringVar(value="")

        self.title("Smemo – Setup-Assistent")
        self.geometry("900x720")
        self.minsize(840, 640)
        try:
            self.configure(background=colors["bg"])
        except tk.TclError:  # pragma: no cover - Theme ohne bg
            pass
        self.transient(parent)
        self._build()
        self.grab_set()
        self.bind("<Escape>", lambda _event: self.destroy())

    # -- Bausteine -----------------------------------------------------------
    def _page(self, notebook: ttk.Notebook, title: str) -> tk.Frame:
        page = tk.Frame(notebook, background=self.colors["bg"])
        notebook.add(page, text=title)
        wrap = tk.Frame(page, background=self.colors["bg"])
        wrap.pack(fill="both", expand=True, padx=14, pady=12)
        return wrap

    def _section(self, parent: tk.Widget, title: str, hint: str = "") -> tk.Frame:
        colors = self.colors
        card = tk.Frame(
            parent,
            background=colors["card"],
            highlightthickness=1,
            highlightbackground=colors["edge"],
            bd=0,
        )
        card.pack(fill="x", pady=(0, 10))
        inner = tk.Frame(card, background=colors["card"])
        inner.pack(fill="x", padx=14, pady=(10, 12))
        tk.Label(
            inner,
            text=title,
            background=colors["card"],
            foreground=colors["muted"],
            font=("Segoe UI Semibold", 9),
        ).pack(anchor="w")
        if hint:
            tk.Label(
                inner,
                text=hint,
                background=colors["card"],
                foreground=colors["muted"],
                font=("Segoe UI", 9),
                wraplength=760,
                justify="left",
                anchor="w",
            ).pack(fill="x", pady=(4, 0))
        return inner

    def _field(
        self,
        parent: tk.Widget,
        row: int,
        label: str,
        var: tk.Variable,
        *,
        show: str = "",
        track: bool = True,
    ) -> ttk.Entry:
        tk.Label(
            parent,
            text=label,
            background=self.colors["card"],
            foreground=self.colors["fg"],
            font=("Segoe UI", 9),
            anchor="w",
        ).grid(row=row, column=0, sticky="w", pady=3)
        entry = ttk.Entry(parent, textvariable=var, width=32, show=show)
        entry.grid(row=row, column=1, sticky="ew", padx=(10, 0), pady=3)
        if track:
            self._lan_entries.append(entry)
        return entry

    def _build(self) -> None:
        colors = self.colors
        wrap = tk.Frame(self, background=colors["bg"])
        wrap.pack(fill="both", expand=True, padx=16, pady=14)
        tk.Label(
            wrap,
            text="Setup-Assistent",
            background=colors["bg"],
            foreground=colors["fg"],
            font=("Segoe UI Semibold", 16),
        ).pack(anchor="w")
        tk.Label(
            wrap,
            text="1 Voraussetzungen · 2 Netzwerk & TLS · 3 Modelle (Hardware) · 4 Datenbank",
            background=colors["bg"],
            foreground=colors["muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(2, 8))

        self.notebook = ttk.Notebook(wrap)
        self.notebook.pack(fill="both", expand=True)
        self._tab_prerequisites()
        self._tab_network()
        self._tab_models()
        self._tab_database()

        footer = tk.Frame(wrap, background=colors["bg"])
        footer.pack(fill="x", pady=(10, 0))
        self.status_label = tk.Label(
            footer,
            text="",
            background=colors["bg"],
            foreground=colors["muted"],
            font=("Segoe UI", 9),
        )
        self.status_label.pack(side="left")
        ttk.Button(
            footer, text="Netzwerk speichern", style="Accent.TButton", command=self._save
        ).pack(side="right")
        ttk.Button(footer, text="Schließen", command=self.destroy).pack(
            side="right", padx=(0, 8)
        )

    # -- 1) Voraussetzungen --------------------------------------------------
    def _tab_prerequisites(self) -> None:
        page = self._page(self.notebook, "1 · Voraussetzungen")
        section = self._section(
            page,
            "VORAUSSETZUNGEN",
            "Docker (Backend + Ollama), Client-Umgebung und Modelle. Fehlt Docker, bitte "
            "Docker Desktop installieren und starten – der Assistent prüft danach erneut.",
        )
        row = tk.Frame(section, background=self.colors["card"])
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(
            row,
            text="Voraussetzungen prüfen",
            command=lambda: self.run_action("Voraussetzungen prüfen", self.actions.requirements),
        ).pack(side="left")
        ttk.Button(
            row,
            text="Fehlendes installieren",
            style="Accent.TButton",
            command=lambda: self.run_action(
                "Fehlendes installieren", lambda: self.actions.install(rebuild=False)
            ),
        ).pack(side="left", padx=(8, 0))
        tk.Label(
            page,
            text=(
                "Die Prüfung und die Installation laufen im Hauptfenster – dort steht "
                "jeder Schritt im Protokoll."
            ),
            background=self.colors["bg"],
            foreground=self.colors["muted"],
            font=("Segoe UI", 9),
            wraplength=760,
            justify="left",
            anchor="w",
        ).pack(fill="x")

    # -- 2) Netzwerk & TLS ---------------------------------------------------
    def _tab_network(self) -> None:
        page = self._page(self.notebook, "2 · Netzwerk & TLS")
        network = self._section(
            page,
            "NETZWERK",
            "Nur lokal = ausschließlich dieser Rechner (http://127.0.0.1:8080). "
            "LAN mit TLS = im Netzwerk erreichbar, aber nur über HTTPS (Caddy).",
        )
        self.lan_var = tk.BooleanVar(value=False)
        toggle = tk.Frame(network, background=self.colors["card"])
        toggle.pack(fill="x", pady=(8, 0))
        ttk.Radiobutton(
            toggle,
            text="Nur lokal",
            value=False,
            variable=self.lan_var,
            command=self._sync_state,
        ).pack(side="left")
        ttk.Radiobutton(
            toggle,
            text="LAN mit TLS",
            value=True,
            variable=self.lan_var,
            command=self._sync_state,
        ).pack(side="left", padx=(16, 0))

        form = tk.Frame(network, background=self.colors["card"])
        form.pack(fill="x", pady=(8, 0))
        form.columnconfigure(1, weight=1)
        self.host_var = tk.StringVar(value=DEFAULT_LAN_HOST)
        self.ip_var = tk.StringVar(value="")
        self.port_var = tk.StringVar(value=str(DEFAULT_TLS_PORT))
        self.pfx_var = tk.StringVar(value=DEFAULT_PFX_PASSWORD)
        self.break_glass_var = tk.BooleanVar(value=True)
        self._field(form, 0, "Hostname (DNS-Name)", self.host_var)
        self._field(form, 1, "Weitere IP-Adressen (kommagetrennt)", self.ip_var)
        self._field(form, 2, "TLS-Port am Host", self.port_var)
        self._field(form, 3, "Passwort (PFX-Export)", self.pfx_var)
        ttk.Checkbutton(
            network,
            text="Break-Glass deaktivieren (Pre-Secret gewährt dann keine Adminrechte)",
            variable=self.break_glass_var,
            style="Card.TCheckbutton",
        ).pack(anchor="w", pady=(8, 0))

        certs = self._section(
            page,
            "ZERTIFIKAT & EXPORT",
            "Erzeugt eine lokale CA und ein Server-Zertifikat (server.crt/server.key für "
            "Caddy) sowie Exporte für Windows (PFX), Linux/macOS (PEM), Android/iOS (DER) "
            "und eine Anleitung unter certs/INSTALL.txt.",
        )
        cert_row = tk.Frame(certs, background=self.colors["card"])
        cert_row.pack(fill="x", pady=(8, 0))
        ttk.Button(
            cert_row,
            text="Zertifikat erzeugen",
            style="Accent.TButton",
            command=self._generate_certificates,
        ).pack(side="left")
        self.help_text = tk.Text(
            certs,
            height=6,
            wrap="word",
            relief="flat",
            bd=0,
            highlightthickness=0,
            background=self.colors["card"],
            foreground=self.colors["fg"],
            font=("Consolas", 9),
            state="disabled",
        )
        self.help_text.pack(fill="both", expand=True, pady=(8, 0))
        self._sync_state()
        self._show_help()

    # -- 3) Modelle ----------------------------------------------------------
    def _tab_models(self) -> None:
        colors = self.colors
        page = self._page(self.notebook, "3 · Modelle")
        section = self._section(
            page,
            "HARDWARE & MODELL-EMPFEHLUNG",
            "Der Assistent liest CPU-Kerne, Arbeitsspeicher und Grafikkarte und schlägt "
            "ein passendes lokales Whisper-Modell vor – starke Hardware bekommt ein "
            "größeres Modell, schwache ein kleineres. Alternativen bleiben wählbar.",
        )
        row = tk.Frame(section, background=colors["card"])
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(
            row,
            text="Hardware erkennen & empfehlen",
            style="Accent.TButton",
            command=self._detect_hardware,
        ).pack(side="left")
        self.hardware_label = tk.Label(
            section,
            text="Noch nicht geprüft.",
            background=colors["card"],
            foreground=colors["muted"],
            font=("Segoe UI", 9),
            wraplength=760,
            justify="left",
            anchor="w",
        )
        self.hardware_label.pack(fill="x", pady=(8, 0))
        self.recommendation_label = tk.Label(
            section,
            text="",
            background=colors["card"],
            foreground=colors["fg"],
            font=("Segoe UI", 9),
            wraplength=760,
            justify="left",
            anchor="w",
        )
        self.recommendation_label.pack(fill="x", pady=(4, 0))
        self.model_choices_frame = tk.Frame(section, background=colors["card"])
        self.model_choices_frame.pack(fill="x", pady=(8, 0))
        apply_row = tk.Frame(section, background=colors["card"])
        apply_row.pack(fill="x", pady=(10, 0))
        ttk.Button(
            apply_row, text="Modell übernehmen", command=self._apply_models
        ).pack(side="left")
        self.model_status = tk.Label(
            apply_row,
            text="",
            background=colors["card"],
            foreground=colors["muted"],
            font=("Segoe UI", 9),
        )
        self.model_status.pack(side="left", padx=(10, 0))
        tk.Label(
            page,
            text=(
                "Gespeichert wird in config.json (whisper_model, whisper_device, "
                "whisper_compute_type, ollama_model). Danach das Backend neu starten."
            ),
            background=colors["bg"],
            foreground=colors["muted"],
            font=("Segoe UI", 9),
            wraplength=760,
            justify="left",
            anchor="w",
        ).pack(fill="x")

    def _detect_hardware(self) -> None:
        self.model_status.configure(text="prüfe Hardware …")
        self.update_idletasks()
        try:
            profile = hardware.detect()
            recommendation = hardware.recommend(profile)
        except Exception as exc:  # noqa: BLE001 - Fehler im Dialog zeigen
            self.model_status.configure(text="")
            messagebox.showerror("Hardware-Erkennung", str(exc), parent=self)
            return
        self._model_recommendation = recommendation
        summary = profile.summary()
        if profile.notes:
            summary += "\n" + "\n".join(profile.notes)
        self.hardware_label.configure(text=summary)
        self.recommendation_label.configure(
            text=f"Empfehlung: {recommendation.label} – {recommendation.reason}"
        )
        self._fill_model_choices(recommendation)
        self.model_status.configure(text="")

    def _fill_model_choices(self, recommendation: hardware.ModelRecommendation) -> None:
        for child in self.model_choices_frame.winfo_children():
            child.destroy()
        self._model_choices = [(f"Empfohlen: {recommendation.label}", recommendation.values)]
        self._model_choices.extend(recommendation.alternatives)
        self._model_var.set(self._model_choices[0][0])
        for label, values in self._model_choices:
            text = (
                f"{label}   ·   {values['whisper_model']} / {values['whisper_device']} / "
                f"{values['whisper_compute_type']}   ·   LLM {values['ollama_model']}"
            )
            ttk.Radiobutton(
                self.model_choices_frame,
                text=text,
                value=label,
                variable=self._model_var,
            ).pack(anchor="w")

    def _apply_models(self) -> None:
        if not self._model_choices:
            messagebox.showinfo(
                "Modell",
                "Bitte zuerst „Hardware erkennen & empfehlen“ ausführen.",
                parent=self,
            )
            return
        selected = self._model_var.get()
        values = next((v for label, v in self._model_choices if label == selected), None)
        if values is None:
            return
        try:
            path = apply_model_values(values, root=self.actions.root)
        except Exception as exc:  # noqa: BLE001 - Fehler im Dialog zeigen
            messagebox.showerror("Speichern fehlgeschlagen", str(exc), parent=self)
            return
        self.model_status.configure(text=f"gespeichert: {path.name}")
        messagebox.showinfo(
            "Modell gespeichert",
            f"Whisper-Modell '{values['whisper_model']}' gespeichert.\n\n{path}\n\n"
            "Backend neu starten, damit die Änderung wirkt.",
            parent=self,
        )

    # -- 4) Datenbank --------------------------------------------------------
    def _tab_database(self) -> None:
        colors = self.colors
        page = self._page(self.notebook, "4 · Datenbank")
        section = self._section(
            page,
            "DATENBANK",
            "SQLite ist der aktive Standard (eine Datei unter data/). PostgreSQL, MariaDB "
            "und SQL Server lassen sich hier konfigurieren und testen – der Betrieb dieser "
            "Server-Datenbanken folgt (siehe docs/DATABASE.md).",
        )
        form = tk.Frame(section, background=colors["card"])
        form.pack(fill="x", pady=(8, 0))
        form.columnconfigure(1, weight=1)
        tk.Label(
            form,
            text="Datenbank",
            background=colors["card"],
            foreground=colors["fg"],
            font=("Segoe UI", 9),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", pady=3)
        self.db_engine_var = tk.StringVar(value=ENGINE_LABELS["sqlite"])
        combo = ttk.Combobox(
            form,
            textvariable=self.db_engine_var,
            values=[ENGINE_LABELS[engine] for engine in ENGINES],
            state="readonly",
            width=44,
        )
        combo.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=3)
        combo.bind("<<ComboboxSelected>>", lambda _event: self._sync_db_fields())

        self.db_host_var = tk.StringVar(value="127.0.0.1")
        self.db_port_var = tk.StringVar(value="")
        self.db_name_var = tk.StringVar(value="smemo")
        self.db_user_var = tk.StringVar(value="smemo")
        self.db_password_var = tk.StringVar(value="")
        self._db_host = self._field(form, 1, "Host", self.db_host_var, track=False)
        self._db_port = self._field(form, 2, "Port", self.db_port_var, track=False)
        self._db_name = self._field(form, 3, "Datenbankname", self.db_name_var, track=False)
        self._db_user = self._field(form, 4, "Benutzer", self.db_user_var, track=False)
        self._db_password = self._field(
            form, 5, "Passwort", self.db_password_var, show=PASSWORD_MASK, track=False
        )

        driver_row = tk.Frame(section, background=colors["card"])
        driver_row.pack(fill="x", pady=(10, 0))
        tk.Label(
            driver_row,
            text="Treiber-Ziel:",
            background=colors["card"],
            foreground=colors["fg"],
            font=("Segoe UI", 9),
        ).pack(side="left")
        self.driver_target_var = tk.StringVar(value=DRIVER_TARGET_THIS)
        target_combo = ttk.Combobox(
            driver_row,
            textvariable=self.driver_target_var,
            values=(DRIVER_TARGET_THIS, DRIVER_TARGET_BACKEND),
            state="readonly",
            width=34,
        )
        target_combo.pack(side="left", padx=(8, 10))
        target_combo.bind("<<ComboboxSelected>>", lambda _event: self._sync_db_fields())
        ttk.Button(
            driver_row, text="Treiber installieren", command=self._install_driver
        ).pack(side="left")
        self._driver_poll = 0

        row = tk.Frame(section, background=colors["card"])
        row.pack(fill="x", pady=(10, 0))
        ttk.Button(row, text="Verbindung testen", command=self._test_db).pack(side="left")
        ttk.Button(row, text="Datenbank anlegen", command=self._create_db).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(
            row, text="Speichern", style="Accent.TButton", command=self._save_db
        ).pack(side="left", padx=(8, 0))
        self.db_status = tk.Label(
            row,
            text="",
            background=colors["card"],
            foreground=colors["muted"],
            font=("Segoe UI", 9),
            wraplength=420,
            justify="left",
        )
        self.db_status.pack(side="left", padx=(10, 0))
        self.db_hint = tk.Label(
            section,
            text="",
            background=colors["card"],
            foreground=colors["muted"],
            font=("Segoe UI", 9),
            wraplength=760,
            justify="left",
            anchor="w",
        )
        self.db_hint.pack(fill="x", pady=(8, 0))
        self._sync_db_fields()

    def _db_engine(self) -> str:
        label = self.db_engine_var.get()
        for engine in ENGINES:
            if ENGINE_LABELS[engine] == label:
                return engine
        return "sqlite"

    def _db_settings(self) -> DatabaseSettings:
        try:
            port = int(str(self.db_port_var.get()).strip() or 0)
        except ValueError:
            port = 0
        return DatabaseSettings(
            engine=self._db_engine(),
            host=self.db_host_var.get().strip(),
            port=port,
            name=self.db_name_var.get().strip(),
            user=self.db_user_var.get().strip(),
            password=self.db_password_var.get(),
        )

    def _sync_db_fields(self) -> None:
        engine = self._db_engine()
        is_sqlite = engine not in SERVER_ENGINES
        state = "disabled" if is_sqlite else "normal"
        for widget in (
            self._db_host,
            self._db_port,
            self._db_name,
            self._db_user,
            self._db_password,
        ):
            widget.configure(state=state)
        if is_sqlite:
            self.db_hint.configure(
                text="SQLite braucht keine Angaben: data/smemo.sqlite3 wird automatisch "
                "angelegt. Empfohlen für Einzelplatz-Installationen."
            )
        else:
            if not str(self.db_port_var.get()).strip():
                self.db_port_var.set(str(default_port(engine)))
            self.db_hint.configure(text=self._driver_hint(engine))
        self.db_status.configure(text="")

    def _driver_target(self) -> str:
        backend = self.driver_target_var.get() == DRIVER_TARGET_BACKEND
        return "backend" if backend else "this"

    def _target_python(self) -> Path | None:
        """Ziel-Python der Treiberprüfung (``None`` = laufender Prozess)."""
        if self._driver_target() != "backend":
            return None
        getter = getattr(self.actions, "backend_python", None)
        if not callable(getter):
            return None
        try:
            return getter()
        except Exception:  # noqa: BLE001 - Prüfung darf nicht scheitern
            return None

    def _driver_hint(self, engine: str) -> str:
        backend = self._driver_target() == "backend"
        target = "Backend-Umgebung (.venv)" if backend else "dieses Python"
        installed = driver_available(engine, python=self._target_python())
        text = (
            f"{ENGINE_LABELS[engine]} · Standardport {default_port(engine)} · "
            f"Treiber-Ziel: {target}. "
        )
        if installed:
            text += "Treiber installiert."
        else:
            text += (
                f"Treiber fehlt: {DRIVER_HINTS.get(engine, 'unbekannt')} – "
                "„Treiber installieren“ ausführen."
            )
        if backend:
            text += (
                " Test und Anlegen laufen im laufenden Python; für den Container den "
                "Treiber zusätzlich in backend/requirements.txt aufnehmen."
            )
        return text

    def _install_driver(self) -> None:
        engine = self._db_engine()
        if engine not in SERVER_ENGINES:
            messagebox.showinfo("Treiber", "SQLite braucht keinen Treiber.", parent=self)
            return
        self.db_status.configure(
            text="installiere Treiber … (Protokoll im Hauptfenster)",
            foreground=self.colors["muted"],
        )
        self.update_idletasks()
        self.run_action(
            "Datenbank-Treiber installieren",
            lambda: self.actions.install_database_driver(
                engine, target=self._driver_target()
            ),
        )
        self._driver_poll = 0
        self.after(1500, self._poll_driver)

    def _poll_driver(self) -> None:
        engine = self._db_engine()
        if engine not in SERVER_ENGINES:
            return
        if driver_available(engine, python=self._target_python()):
            self.db_status.configure(
                text="Treiber installiert.", foreground=self.colors["ok"]
            )
            self.db_hint.configure(text=self._driver_hint(engine))
            return
        self._driver_poll += 1
        if self._driver_poll <= 12:
            self.after(1500, self._poll_driver)
            return
        self.db_status.configure(
            text="Treiber noch nicht gefunden – Protokoll im Hauptfenster prüfen.",
            foreground=self.colors["bad"],
        )

    def _create_db(self) -> None:
        settings = self._db_settings()
        self.db_status.configure(
            text="lege Datenbank an …", foreground=self.colors["muted"]
        )
        self.update_idletasks()
        ok, message = create_database(settings, root=self.actions.root)
        self.db_status.configure(
            text=message, foreground=self.colors["ok"] if ok else self.colors["bad"]
        )
        if ok:
            self.db_hint.configure(text=self._driver_hint(settings.engine))

    def _test_db(self) -> None:
        settings = self._db_settings()
        self.db_status.configure(text="prüfe …", foreground=self.colors["muted"])
        self.update_idletasks()
        ok, message = check_connection(settings, root=self.actions.root)
        self.db_status.configure(
            text=message, foreground=self.colors["ok"] if ok else self.colors["bad"]
        )

    def _save_db(self) -> None:
        settings = self._db_settings()
        try:
            path = apply_database_settings(settings, root=self.actions.root)
        except Exception as exc:  # noqa: BLE001 - Fehler im Dialog zeigen
            messagebox.showerror("Speichern fehlgeschlagen", str(exc), parent=self)
            return
        self.db_status.configure(
            text=f"gespeichert: {path.name}", foreground=self.colors["ok"]
        )
        if settings.is_sqlite:
            messagebox.showinfo(
                "Datenbank gespeichert",
                "SQLite ist aktiv (data/smemo.sqlite3).\n\nDanach das Backend neu starten.",
                parent=self,
            )
        else:
            messagebox.showinfo(
                "Datenbank gespeichert",
                f"{settings.label}\n\nDie Zugangsdaten stehen in der .env. Der Betrieb "
                "dieser Server-Datenbank ist noch nicht implementiert – das Backend nutzt "
                "weiterhin SQLite (siehe docs/DATABASE.md).",
                parent=self,
            )

    # -- Netzwerk: Zustand, Zertifikate, Speichern ---------------------------
    def _sync_state(self) -> None:
        state = "normal" if self.lan_var.get() else "disabled"
        for entry in self._lan_entries:
            entry.configure(state=state)

    def _show_help(self, text: str = "") -> None:
        if not text:
            text = (
                "Ablauf nach dem Speichern:\n"
                "1) Backend neu starten (Launcher -> „Backend starten“).\n"
                "2) Root-CA auf den Geräten installieren (siehe certs/INSTALL.txt).\n"
                "3) Smemo im Browser/App über https://<host>:<port> öffnen.\n\n"
                "Die CA bleibt lokal – ohne sie zeigt der Browser eine Warnung."
            )
        self.help_text.configure(state="normal")
        self.help_text.delete("1.0", "end")
        self.help_text.insert("end", text)
        self.help_text.configure(state="disabled")

    def _choices(self) -> LanSettings:
        enabled = bool(self.lan_var.get())
        hostname = validate_hostname(self.host_var.get()) if enabled else DEFAULT_LAN_HOST
        try:
            port = int(str(self.port_var.get()).strip() or DEFAULT_TLS_PORT)
        except ValueError:
            raise ValueError("Der TLS-Port muss eine Zahl sein (z. B. 8443).") from None
        if enabled and not (1 <= port <= 65535):
            raise ValueError("Der TLS-Port muss zwischen 1 und 65535 liegen.")
        return LanSettings(
            enabled=enabled,
            hostname=hostname,
            ip_addresses=parse_ip_list(self.ip_var.get()) if enabled else (),
            tls_port=port,
            pfx_password=self.pfx_var.get().strip() or DEFAULT_PFX_PASSWORD,
            disable_break_glass=bool(self.break_glass_var.get()),
        )

    def _apply(self, *, create_certs: bool, force_certs: bool = False) -> WizardResult | None:
        try:
            choices = self._choices()
        except ValueError as exc:
            messagebox.showerror("Ungültige Eingabe", str(exc), parent=self)
            return None
        self.status_label.configure(text="Speichere Einstellungen …")
        self.update_idletasks()
        try:
            result = apply_lan_settings(
                choices,
                root=self.actions.root,
                create_certs=create_certs,
                force_certs=force_certs,
            )
        except Exception as exc:  # noqa: BLE001 - Fehler im Dialog zeigen
            self.status_label.configure(text="")
            messagebox.showerror("Speichern fehlgeschlagen", str(exc), parent=self)
            return None
        self.status_label.configure(
            text="Einstellungen gespeichert." if result.ok else "Zertifikat fehlgeschlagen."
        )
        if result.certificate_error:
            messagebox.showerror("Zertifikat", result.certificate_error, parent=self)
        self.result = result
        if self.on_saved is not None:
            self.on_saved(result)
        return result

    def _generate_certificates(self) -> None:
        if not self.lan_var.get():
            messagebox.showinfo(
                "Nur lokal",
                "Zertifikate werden nur im LAN-Modus benötigt. Bitte „LAN mit TLS“ wählen.",
                parent=self,
            )
            return
        result = self._apply(create_certs=True, force_certs=True)
        if result is None:
            return
        instructions = result.instructions_path
        if instructions is not None and instructions.is_file():
            try:
                self._show_help(instructions.read_text(encoding="utf-8"))
            except OSError:
                self._show_help()

    def _save(self) -> None:
        result = self._apply(create_certs=bool(self.lan_var.get()))
        if result is not None and result.ok:
            self.destroy()


__all__ = ["SetupWizardDialog"]
