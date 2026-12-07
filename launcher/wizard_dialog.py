"""Dialog des Setup-Assistenten: Voraussetzungen, LAN/TLS und Zertifikate."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Callable

from .wizard import (
    DEFAULT_LAN_HOST,
    DEFAULT_PFX_PASSWORD,
    DEFAULT_TLS_PORT,
    LanSettings,
    WizardResult,
    apply_lan_settings,
    parse_ip_list,
    validate_hostname,
)


class SetupWizardDialog(tk.Toplevel):
    """Führt durch Einrichtung, Netzwerk-Wahl und Zertifikats-Export."""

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

        self.title("Smemo – Setup-Assistent")
        self.geometry("820x640")
        self.minsize(760, 580)
        try:
            self.configure(background=colors["bg"])
        except tk.TclError:  # pragma: no cover - Theme ohne bg
            pass
        self.transient(parent)
        self._lan_entries: list[ttk.Entry] = []
        self._build()
        self.grab_set()
        self.bind("<Escape>", lambda _event: self.destroy())

    # -- Aufbau --------------------------------------------------------------
    def _section(self, parent: tk.Widget, title: str, hint: str) -> tk.Frame:
        colors = self.colors
        card = tk.Frame(
            parent,
            background=colors["card"],
            highlightthickness=1,
            highlightbackground=colors["edge"],
            bd=0,
        )
        card.pack(fill="x", pady=(10, 0))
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
                wraplength=740,
                justify="left",
                anchor="w",
            ).pack(fill="x", pady=(4, 0))
        return inner

    def _field(self, parent: tk.Widget, row: int, label: str, var: tk.StringVar) -> None:
        tk.Label(
            parent,
            text=label,
            background=self.colors["card"],
            foreground=self.colors["fg"],
            font=("Segoe UI", 9),
            anchor="w",
        ).grid(row=row, column=0, sticky="w", pady=3)
        entry = ttk.Entry(parent, textvariable=var, width=34)
        entry.grid(row=row, column=1, sticky="ew", padx=(10, 0), pady=3)
        if not label.lower().startswith("passwort"):
            self._lan_entries.append(entry)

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
            text=(
                "1) Voraussetzungen prüfen/installieren   2) Netzwerk wählen "
                "(lokal oder LAN mit TLS)   3) Zertifikat erzeugen und exportieren"
            ),
            background=colors["bg"],
            foreground=colors["muted"],
            font=("Segoe UI", 9),
            wraplength=780,
            justify="left",
        ).pack(anchor="w", pady=(2, 0))

        # -- 1) Voraussetzungen ---------------------------------------------
        first = self._section(
            wrap,
            "1) VORAUSSETZUNGEN",
            "Docker (Backend + Ollama), Client-Umgebung und Modelle. Fehlt Docker, bitte "
            "Docker Desktop installieren und starten – der Assistent prüft danach erneut.",
        )
        row = tk.Frame(first, background=colors["card"])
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

        # -- 2) Netzwerk -----------------------------------------------------
        network = self._section(
            wrap,
            "2) NETZWERK",
            "Nur lokal = ausschließlich dieser Rechner (http://127.0.0.1:8080). "
            "LAN mit TLS = im Netzwerk erreichbar, aber nur über HTTPS (Caddy).",
        )
        self.lan_var = tk.BooleanVar(value=False)
        toggle = tk.Frame(network, background=colors["card"])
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

        form = tk.Frame(network, background=colors["card"])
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

        # -- 3) Zertifikate --------------------------------------------------
        certs = self._section(
            wrap,
            "3) ZERTIFIKAT & EXPORT",
            "Erzeugt eine lokale CA und ein Server-Zertifikat (server.crt/server.key für Caddy) "
            "sowie Exporte für Windows (PFX), Linux/macOS (PEM), Android/iOS (DER) und eine "
            "Anleitung unter certs/INSTALL.txt.",
        )
        cert_row = tk.Frame(certs, background=colors["card"])
        cert_row.pack(fill="x", pady=(8, 0))
        ttk.Button(
            cert_row,
            text="Zertifikat erzeugen",
            style="Accent.TButton",
            command=self._generate_certificates,
        ).pack(side="left")
        self.status_label = tk.Label(
            cert_row,
            text="",
            background=colors["card"],
            foreground=colors["muted"],
            font=("Segoe UI", 9),
        )
        self.status_label.pack(side="left", padx=(10, 0))
        self.help_text = tk.Text(
            certs,
            height=8,
            wrap="word",
            relief="flat",
            bd=0,
            highlightthickness=0,
            background=colors["card"],
            foreground=colors["fg"],
            font=("Consolas", 9),
            state="disabled",
        )
        self.help_text.pack(fill="both", expand=True, pady=(8, 0))

        footer = tk.Frame(wrap, background=colors["bg"])
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(
            footer, text="Speichern", style="Accent.TButton", command=self._save
        ).pack(side="right")
        ttk.Button(footer, text="Schließen", command=self.destroy).pack(
            side="right", padx=(0, 8)
        )
        self._sync_state()
        self._show_help()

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

    # -- Aktionen ------------------------------------------------------------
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

    def _apply(self, *, create_certs: bool) -> WizardResult | None:
        try:
            choices = self._choices()
        except ValueError as exc:
            messagebox.showerror("Ungültige Eingabe", str(exc), parent=self)
            return None
        self.status_label.configure(text="Speichere Einstellungen …")
        self.update_idletasks()
        try:
            result = apply_lan_settings(
                choices, root=self.actions.root, create_certs=create_certs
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
        result = self._apply(create_certs=True)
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
