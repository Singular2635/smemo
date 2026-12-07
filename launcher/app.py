"""Fenster des Smemo-Launchers: Backend, Frontend, Aufnahme und Einrichtung."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk
from typing import Any

from . import __version__
from .actions import CheckResult, LauncherActions
from .logbook import Logbook
from .paths import platform_label, project_root
from .settings import read_raw
from .settings_dialog import SettingsDialog
from .theme import configure_theme
from .wizard_dialog import SetupWizardDialog

POLL_MS = 120
STATUS_MS = 8000


class LauncherApp:
    """Hauptfenster mit Buttons, Status und Protokoll."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.colors = configure_theme(root)
        self.root.title("Smemo – Launcher")
        self.root.geometry("980x780")
        self.root.minsize(900, 680)

        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.actions = LauncherActions(on_output=lambda line: self._post("log", line))
        # Jede Zeile zusätzlich auf Platte – auch wenn das Fenster zu ist.
        self.logbook = Logbook(self.actions.root / "launcher.log")
        self.buttons: dict[str, ttk.Button] = {}
        self._busy = False
        self._closing = False
        self._docker_ok = True
        self._docker_fixable = False
        self._status_job: str | None = None
        self._poll_job: str | None = None

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_job = self.root.after(POLL_MS, self._poll)
        try:
            self.actions.ensure_settings()
        except Exception as exc:  # noqa: BLE001 - Datei ist optional
            self._log(f"Einstellungen konnten nicht angelegt werden: {exc}")
        self._log(f"Smemo-Launcher {__version__} – {platform_label()}")
        self._log(f"Projektordner: {self.actions.root}")
        self._log(f"Protokoll: {self.logbook.path}")
        self._refresh_status()
        self._schedule_status()

    # -- Infrastruktur -------------------------------------------------------
    def _post(self, kind: str, payload: Any) -> None:
        self.events.put((kind, payload))

    def _start_thread(self, target: Callable[[], Any]) -> threading.Thread:
        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        return thread

    def _poll(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                self._handle(kind, payload)
        except queue.Empty:
            pass
        if not self._closing:
            self._poll_job = self.root.after(POLL_MS, self._poll)

    def _handle(self, kind: str, payload: Any) -> None:
        if kind == "log":
            self._log(str(payload))
        elif kind == "status":
            self._apply_status(dict(payload))
        elif kind == "checks":
            self._show_checks(list(payload))
        elif kind == "error":
            self._log(f"FEHLER: {payload}")
            self._set_state(str(payload), self.colors["bad"])
        elif kind == "done":
            label, result = payload
            self._done(label, result)
        elif kind == "idle":
            self._busy = False
            self._sync_buttons()

    def _run(self, label: str, func: Callable[[], Any]) -> None:
        if self._busy:
            return
        self._busy = True
        self._set_state(label, self.colors["warn"])
        self._sync_buttons()

        def worker() -> None:
            try:
                result = func()
            except Exception as exc:  # noqa: BLE001 - Fehler im Fenster zeigen
                self._post("error", f"{type(exc).__name__}: {exc}")
            else:
                self._post("done", (label, result))
            finally:
                self._post("idle", None)

        self._start_thread(worker)

    def _done(self, label: str, result: Any) -> None:
        if isinstance(result, bool):
            if result:
                self._set_state(f"{label}: fertig", self.colors["ok"])
            else:
                self._set_state(f"{label}: nicht erfolgreich", self.colors["bad"])
                self._show_failure(label)
        elif isinstance(result, (list, tuple)):
            self._show_checks(list(result))
        elif isinstance(result, str):
            self._set_state(result, self.colors["ok"])
        elif result is None:
            self._set_state(f"{label}: fertig", self.colors["ok"])
        self._refresh_status()

    def _show_failure(self, label: str) -> None:
        """Bei einem Fehlschlag die letzten Protokollzeilen als Dialog zeigen.

        Sonst steht der Grund nur im Protokollfeld – bei einem kleinen Fenster
        oder einem Start über den Dateimanager sieht man ihn sonst nicht.
        """
        tail = self.logbook.tail(14)
        detail = "\n".join(tail) if tail else "Keine Ausgabe vorhanden."
        try:
            messagebox.showwarning(
                f"{label} – nicht erfolgreich",
                f"{detail}\n\nVollständiges Protokoll: {self.logbook.path}",
                parent=self.root,
            )
        except tk.TclError:  # pragma: no cover - Fenster bereits geschlossen
            pass

    # -- Status --------------------------------------------------------------
    def _schedule_status(self) -> None:
        if self._closing:
            return
        self._status_job = self.root.after(STATUS_MS, self._poll_status)

    def _poll_status(self) -> None:
        self._status_job = None
        if not self._busy and not self._closing:
            self._refresh_status()
        self._schedule_status()

    def _refresh_status(self) -> None:
        if self._busy or self._closing:
            return
        self._start_thread(lambda: self._post("status", self.actions.status()))

    def _apply_status(self, status: dict[str, Any]) -> None:
        if status.get("backend"):
            self.backend_label.configure(
                text=f"● Backend läuft – {status.get('url')}", foreground=self.colors["ok"]
            )
        else:
            self.backend_label.configure(
                text="● Backend nicht erreichbar", foreground=self.colors["bad"]
            )
        docker = "Docker bereit" if status.get("docker") else "Docker nicht bereit"
        client = "Client bereit" if status.get("client") else "Client fehlt"
        self.hint_meta.configure(text=f"{docker} · {client} · {status.get('url')}")
        self._docker_ok = bool(status.get("docker"))
        self._docker_fixable = bool(status.get("docker_fix"))
        if self._docker_ok:
            self.docker_label.configure(text="", foreground=self.colors["bad"])
        else:
            reason = str(status.get("docker_problem") or "Docker läuft nicht.").strip()
            self.docker_label.configure(
                text=(
                    "Backend kann nicht gestartet werden, weil Docker nicht "
                    f"gestartet werden kann: {reason}"
                ),
                foreground=self.colors["bad"],
            )
        self._sync_buttons()

    def _set_state(self, text: str, color: str) -> None:
        self.state_label.configure(text=text, foreground=color)

    def _sync_buttons(self) -> None:
        for key, button in self.buttons.items():
            # Backend-Start ist ohne Docker nicht möglich (sonst nur Fehlermeldung).
            disabled = self._busy or (key == "backend" and not self._docker_ok)
            if key == "dockaccess":
                # Nur anbieten, wenn der Socket-Zugriff wirklich fehlt.
                disabled = self._busy or not self._docker_fixable
            button.configure(state="disabled" if disabled else "normal")

    def _log(self, message: str) -> None:
        if self._closing:
            return
        self.logbook.write(message)
        self.log_widget.configure(state="normal")
        self.log_widget.insert("end", message + "\n")
        self.log_widget.see("end")
        self.log_widget.configure(state="disabled")

    def _show_checks(self, checks: list[CheckResult]) -> None:
        self.checks_widget.configure(state="normal")
        self.checks_widget.delete("1.0", "end")
        for check in checks:
            line = f"{check.symbol} {check.name}"
            if check.detail:
                line += f" – {check.detail}"
            if not check.ok and check.hint:
                line += f"\n      → {check.hint}"
            self.checks_widget.insert("end", line + "\n")
        self.checks_widget.configure(state="disabled")
        fehlend = [check.name for check in checks if not check.ok and not check.optional]
        if fehlend:
            self._set_state("Fehlt: " + ", ".join(fehlend), self.colors["bad"])
        else:
            self._set_state("Alle Pflicht-Voraussetzungen erfüllt", self.colors["ok"])

    # -- Aufbau --------------------------------------------------------------
    def _card(self, parent: tk.Widget) -> tk.Frame:
        card = tk.Frame(
            parent,
            background=self.colors["card"],
            highlightthickness=1,
            highlightbackground=self.colors["edge"],
            bd=0,
        )
        card.pack(fill="x", pady=(12, 0))
        inner = tk.Frame(card, background=self.colors["card"])
        inner.pack(fill="x", padx=16, pady=(12, 14))
        return inner

    def _title(self, parent: tk.Widget, text: str) -> None:
        tk.Label(
            parent,
            text=text,
            background=self.colors["card"],
            foreground=self.colors["muted"],
            font=("Segoe UI Semibold", 9),
        ).pack(anchor="w")

    def _text(self, parent: tk.Widget, text: str, *, muted: bool = True) -> None:
        tk.Label(
            parent,
            text=text,
            background=self.colors["card"],
            foreground=self.colors["muted"] if muted else self.colors["fg"],
            font=("Segoe UI", 9),
            justify="left",
            wraplength=880,
            anchor="w",
        ).pack(fill="x", pady=(6, 0))

    def _button(
        self,
        parent: tk.Widget,
        key: str,
        text: str,
        command: Callable[[], None],
        *,
        style: str | None = None,
        side: str = "left",
        padx: tuple[int, int] = (0, 8),
    ) -> ttk.Button:
        button = ttk.Button(parent, text=text, command=command)
        if style:
            button.configure(style=style)
        button.pack(side=side, padx=padx)
        self.buttons[key] = button
        return button

    def _build_ui(self) -> None:
        wrap = tk.Frame(self.root, background=self.colors["bg"])
        wrap.pack(fill="both", expand=True, padx=18, pady=14)

        header = tk.Frame(wrap, background=self.colors["bg"])
        header.pack(fill="x")
        tk.Label(
            header,
            text="Smemo",
            background=self.colors["bg"],
            foreground=self.colors["fg"],
            font=("Segoe UI Semibold", 20),
        ).pack(side="left")
        tk.Label(
            header,
            text="Aufnahmen, Transkripte & Einrichtung",
            background=self.colors["bg"],
            foreground=self.colors["muted"],
            font=("Segoe UI", 10),
        ).pack(side="left", padx=(12, 0), pady=(6, 0))
        self._button(header, "refresh", "Aktualisieren", self._refresh_status, side="right")
        self._button(
            header,
            "wizard",
            "Setup-Assistent",
            self._cmd_open_wizard,
            side="right",
            padx=(8, 0),
        )
        self._button(
            header,
            "settings",
            "Einstellungen",
            self._cmd_open_settings,
            side="right",
            padx=(8, 0),
        )

        self.backend_label = tk.Label(
            wrap,
            text="● Status wird geprüft …",
            background=self.colors["bg"],
            foreground=self.colors["warn"],
            font=("Segoe UI", 10),
        )
        self.backend_label.pack(fill="x", pady=(10, 0))
        self.hint_meta = tk.Label(
            wrap,
            text="",
            background=self.colors["bg"],
            foreground=self.colors["muted"],
            font=("Segoe UI", 9),
        )
        self.hint_meta.pack(fill="x", pady=(2, 0))
        self.state_label = tk.Label(
            wrap,
            text="bereit",
            background=self.colors["bg"],
            foreground=self.colors["muted"],
            font=("Segoe UI", 9),
        )
        self.state_label.pack(fill="x", pady=(4, 0))
        self.docker_label = tk.Label(
            wrap,
            text="",
            background=self.colors["bg"],
            foreground=self.colors["bad"],
            font=("Segoe UI", 9),
            wraplength=880,
            justify="left",
            anchor="w",
        )
        self.docker_label.pack(fill="x", pady=(2, 0))

        self._build_server_card(wrap)
        self._build_record_card(wrap)
        self._build_setup_card(wrap)
        self._build_log_card(wrap)
        self._sync_buttons()

    def _build_server_card(self, parent: tk.Widget) -> None:
        inner = self._card(parent)
        self._title(inner, "SERVER & OBERFLÄCHE")
        row = tk.Frame(inner, background=self.colors["card"])
        row.pack(fill="x", pady=(8, 0))
        self._button(
            row,
            "backend",
            "Backend starten",
            self._cmd_start_backend,
            style="Accent.TButton",
            padx=(0, 10),
        )
        self._button(row, "frontend", "Frontend öffnen", self._cmd_open_frontend)
        self._button(row, "stop", "Backend stoppen", self._cmd_stop_backend, style="Danger.TButton")
        self._text(
            inner,
            "Backend = Docker-Container (API + Web-UI) inkl. Ollama. "
            "Frontend = Web-Oberfläche im Browser.",
        )

    def _build_record_card(self, parent: tk.Widget) -> None:
        inner = self._card(parent)
        self._title(inner, "AUFNAHME")
        row = tk.Frame(inner, background=self.colors["card"])
        row.pack(fill="x", pady=(8, 0))
        self._button(
            row,
            "recorder",
            "Aufnahme-Fenster öffnen",
            self._cmd_start_recorder,
            style="Accent.TButton",
            padx=(0, 10),
        )
        self._text(
            inner,
            "Mikrofon, Ausgänge und Programme (z. B. Teams) wählen, Pegel prüfen, "
            "Aufnahme starten/pausieren/stoppen.",
        )

    def _build_setup_card(self, parent: tk.Widget) -> None:
        inner = self._card(parent)
        self._title(inner, "EINRICHTUNG & VORAUSSETZUNGEN")
        row = tk.Frame(inner, background=self.colors["card"])
        row.pack(fill="x", pady=(8, 0))
        self._button(
            row,
            "check",
            "Voraussetzungen prüfen",
            self._cmd_check,
            padx=(0, 10),
        )
        self._button(
            row,
            "install",
            "Fehlendes installieren",
            self._cmd_install,
            style="Accent.TButton",
            padx=(0, 10),
        )
        self._button(
            row,
            "dockaccess",
            "Docker-Zugriff einrichten",
            self._cmd_fix_docker,
            padx=(0, 14),
        )
        self.rebuild_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            row,
            text="Image neu bauen",
            variable=self.rebuild_var,
            style="Card.TCheckbutton",
        ).pack(side="left")
        self._text(
            inner,
            "Fehlt der Zugriff auf den Docker-Socket, richtet „Docker-Zugriff "
            "einrichten“ die Gruppe ein – ohne Ab- und Anmelden.",
        )
        self.checks_widget = tk.Text(
            inner,
            height=7,
            wrap="word",
            relief="flat",
            bd=0,
            highlightthickness=0,
            background=self.colors["card"],
            foreground=self.colors["fg"],
            font=("Consolas", 9),
            state="disabled",
        )
        self.checks_widget.pack(fill="x", pady=(10, 0))
        self.checks_widget.configure(state="normal")
        self.checks_widget.insert("end", "Noch nicht geprüft – „Voraussetzungen prüfen“ wählen.")
        self.checks_widget.configure(state="disabled")

    def _build_log_card(self, parent: tk.Widget) -> None:
        card = tk.Frame(
            parent,
            background=self.colors["card"],
            highlightthickness=1,
            highlightbackground=self.colors["edge"],
            bd=0,
        )
        card.pack(fill="both", expand=True, pady=(12, 0))
        inner = tk.Frame(card, background=self.colors["card"])
        inner.pack(fill="both", expand=True, padx=12, pady=(10, 12))
        header = tk.Frame(inner, background=self.colors["card"])
        header.pack(fill="x")
        self._title(header, "PROTOKOLL")
        self._button(header, "clear", "Leeren", self._clear_log, side="right")
        self.log_widget = tk.Text(
            inner,
            height=10,
            wrap="word",
            relief="flat",
            bd=0,
            highlightthickness=0,
            background=self.colors["card"],
            foreground=self.colors["fg"],
            insertbackground=self.colors["fg"],
            font=("Consolas", 9),
            state="disabled",
        )
        scrollbar = ttk.Scrollbar(inner, orient="vertical", command=self.log_widget.yview)
        self.log_widget.configure(yscrollcommand=scrollbar.set, state="disabled")
        scrollbar.pack(side="right", fill="y")
        self.log_widget.pack(side="left", fill="both", expand=True, pady=(6, 0))

    def _clear_log(self) -> None:
        self.log_widget.configure(state="normal")
        self.log_widget.delete("1.0", "end")
        self.log_widget.configure(state="disabled")

    # -- Aktionen ------------------------------------------------------------
    def _cmd_start_backend(self) -> None:
        self._run("Backend starten", lambda: self.actions.start_backend())

    def _cmd_open_frontend(self) -> None:
        try:
            url = self.actions.open_frontend()
        except Exception as exc:  # noqa: BLE001 - Browser darf nicht crashen
            self._set_state(f"Browser: {exc}", self.colors["bad"])
            return
        self._set_state(f"Browser geöffnet: {url}", self.colors["ok"])

    def _cmd_stop_backend(self) -> None:
        self._run("Backend stoppen", self.actions.stop_backend)

    def _cmd_start_recorder(self) -> None:
        self._run("Aufnahme-Fenster", self.actions.start_recorder)

    def _cmd_check(self) -> None:
        self._run("Voraussetzungen prüfen", self.actions.requirements)

    def _cmd_open_settings(self) -> None:
        """Formular für config.json öffnen (Token/Secrets bleiben in .env)."""
        try:
            read_raw(root=self.actions.root)
        except ValueError as exc:
            messagebox.showwarning(
                "config.json",
                f"{exc}\n\nEs werden Standardwerte angezeigt.",
                parent=self.root,
            )
        dialog = SettingsDialog(
            self.root,
            colors=self.colors,
            values=self.actions.load_settings(),
            on_save=self.actions.save_settings,
        )
        self.root.wait_window(dialog)
        if dialog.saved_values is None:
            return
        self._set_state(f"Einstellungen gespeichert: {dialog.saved_path}", self.colors["ok"])
        if messagebox.askyesno(
            "Neustart",
            "Backend jetzt neu starten, damit die Änderungen wirken?",
            parent=self.root,
        ):
            self._run("Backend neu starten", self.actions.restart_backend)

    def _cmd_open_wizard(self) -> None:
        """Setup-Assistent: Voraussetzungen, LAN/TLS und Zertifikate."""
        dialog = SetupWizardDialog(
            self.root,
            colors=self.colors,
            actions=self.actions,
            run_action=lambda label, func: self._run(label, func),
            on_saved=self._on_wizard_saved,
        )
        self.root.wait_window(dialog)

    def _on_wizard_saved(self, result: Any) -> None:
        """Rückmeldung des Assistenten ins Protokoll schreiben."""
        for message in getattr(result, "messages", []) or []:
            self._log("  " + str(message))
        instructions = getattr(result, "instructions_path", None)
        if instructions:
            self._log(f"Anleitung zur CA-Installation: {instructions}")
        self._set_state("Einrichtung gespeichert – Backend neu starten", self.colors["ok"])
        try:
            self.actions.refresh()
        except Exception:  # noqa: BLE001 - Anzeige darf nicht scheitern
            pass

    def _cmd_install(self) -> None:
        rebuild = bool(self.rebuild_var.get())
        self._run(
            "Fehlendes installieren",
            lambda: self.actions.install(rebuild=rebuild),
        )

    def _cmd_fix_docker(self) -> None:
        """Gruppe „docker“ einrichten (ohne Ab- und Anmelden)."""
        self._run("Docker-Zugriff einrichten", self.actions.fix_docker_access)

    def _on_close(self) -> None:
        self._closing = True
        for job in (self._poll_job, self._status_job):
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except tk.TclError:
                    pass
        self._poll_job = None
        self._status_job = None
        self.root.destroy()


def run_checks() -> int:
    """Konsolenmodus (``python smemo.py --check``) für Skripte/Diagnose."""
    actions = LauncherActions(on_output=lambda line: None)
    checks = actions.requirements()
    for check in checks:
        detail = f" ({check.detail})" if check.detail else ""
        prefix = "OK   " if check.ok else ("INFO " if check.optional else "FEHLT")
        print(f"[{prefix}] {check.name}{detail}")
        if not check.ok and check.hint:
            print(f"         -> {check.hint}")
    missing = [check for check in checks if not check.ok and not check.optional]
    print()
    print(
        "Alles bereit."
        if not missing
        else "Fehlt: " + ", ".join(check.name for check in missing)
    )
    return 0 if not missing else 1


def run_start_backend() -> int:
    """Konsolenmodus (``--start-backend``): Backend starten, alles live zeigen.

    Nützlich, wenn im Fenster „nichts passiert“: Hier sieht man jede Zeile,
    inklusive Container-Status und API-Protokoll bei einem Fehlschlag.
    """
    project = project_root()
    logbook = Logbook(project / "launcher.log")

    def emit(line: str) -> None:
        print(line, flush=True)
        logbook.write(line)

    actions = LauncherActions(on_output=emit)
    print(f"Projektordner: {actions.root}")
    print(f"Protokoll:     {logbook.path}")
    ok = actions.start_backend()
    print()
    print("Backend läuft." if ok else "Backend konnte nicht gestartet werden.")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    arguments = list(argv or [])
    if "--check" in arguments:
        return run_checks()
    if "--start-backend" in arguments:
        return run_start_backend()
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"FEHLER: Tkinter nicht verfügbar ({exc}).", file=sys.stderr)
        return 1
    LauncherApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
