"""Formular für ``config.json`` (Launcher → „Einstellungen“)."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Callable

from .settings import FIELDS, GROUPS, SettingField, coerce, field_groups

EMPTY_LABEL = "(leer)"


class SettingsDialog(tk.Toplevel):
    """Modal-Dialog mit einer Registerkarte je Gruppe."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        colors: dict[str, str],
        values: dict[str, Any],
        on_save: Callable[[dict[str, Any]], Any],
    ) -> None:
        super().__init__(parent)
        self.colors = colors
        self.on_save = on_save
        self.saved_values: dict[str, Any] | None = None
        self.saved_path: Any = None
        self._vars: dict[str, tk.Variable] = {}
        self._choice_maps: dict[str, dict[str, str]] = {}

        self.title("Smemo – Einstellungen")
        self.geometry("780x580")
        self.minsize(700, 500)
        try:
            self.configure(background=colors["bg"])
        except tk.TclError:
            pass
        self.transient(parent)
        self._build(values)
        self.grab_set()
        self.bind("<Escape>", lambda _event: self._cancel())

    # -- Aufbau --------------------------------------------------------------
    def _build(self, values: dict[str, Any]) -> None:
        colors = self.colors
        wrap = tk.Frame(self, background=colors["bg"])
        wrap.pack(fill="both", expand=True, padx=16, pady=14)

        tk.Label(
            wrap,
            text="Einstellungen (config.json)",
            background=colors["bg"],
            foreground=colors["fg"],
            font=("Segoe UI Semibold", 14),
        ).pack(anchor="w")
        tk.Label(
            wrap,
            text=(
                "Diese Werte liegen in config.json. Token und API-Keys bleiben in .env. "
                "Änderungen wirken nach einem Neustart des Backends."
            ),
            background=colors["bg"],
            foreground=colors["muted"],
            font=("Segoe UI", 9),
            wraplength=720,
            justify="left",
        ).pack(anchor="w", pady=(2, 10))

        notebook = ttk.Notebook(wrap)
        notebook.pack(fill="both", expand=True)
        grouped = field_groups()
        for group in GROUPS:
            frame = tk.Frame(notebook, background=colors["card"])
            notebook.add(frame, text=group)
            self._fill_group(frame, grouped.get(group, []), values)

        footer = tk.Frame(wrap, background=colors["bg"])
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(
            footer, text="Speichern", style="Accent.TButton", command=self._save
        ).pack(side="right")
        ttk.Button(footer, text="Abbrechen", command=self._cancel).pack(
            side="right", padx=(0, 8)
        )

    def _fill_group(
        self, parent: tk.Widget, fields: list[SettingField], values: dict[str, Any]
    ) -> None:
        colors = self.colors
        inner = tk.Frame(parent, background=colors["card"])
        inner.pack(fill="both", expand=True, padx=14, pady=10)
        row = 0
        for field in fields:
            tk.Label(
                inner,
                text=field.label,
                background=colors["card"],
                foreground=colors["fg"],
                font=("Segoe UI", 10),
                anchor="w",
            ).grid(row=row, column=0, sticky="w", pady=4)
            widget = self._make_widget(inner, field, values.get(field.key, field.default))
            widget.grid(row=row, column=1, sticky="ew", padx=(12, 0), pady=4)
            row += 1
            if field.help:
                tk.Label(
                    inner,
                    text=field.help,
                    background=colors["card"],
                    foreground=colors["muted"],
                    font=("Segoe UI", 8),
                    anchor="w",
                    justify="left",
                    wraplength=560,
                ).grid(row=row, column=0, columnspan=2, sticky="w", pady=(0, 6))
                row += 1
        inner.columnconfigure(1, weight=1)

    def _make_widget(
        self, parent: tk.Widget, field: SettingField, value: Any
    ) -> tk.Widget:
        if field.kind == "bool":
            var: tk.Variable = tk.BooleanVar(value=bool(value))
            widget: tk.Widget = ttk.Checkbutton(
                parent, text="aktiv", variable=var, style="Card.TCheckbutton"
            )
        elif field.kind == "choice":
            labels = tuple(
                EMPTY_LABEL if choice == "" else choice for choice in field.choices
            )
            self._choice_maps[field.key] = {
                label: choice for label, choice in zip(labels, field.choices)
            }
            current = "" if value is None else str(value)
            label = EMPTY_LABEL if current == "" and "" in field.choices else current
            var = tk.StringVar(value=label)
            widget = ttk.Combobox(
                parent, textvariable=var, values=labels, state="readonly", width=26
            )
        else:
            var = tk.StringVar(value=_format_value(field, value))
            widget = ttk.Entry(parent, textvariable=var, width=34)
        self._vars[field.key] = var
        return widget

    # -- Aktionen ------------------------------------------------------------
    def _collect(self) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for field in FIELDS:
            raw = self._vars[field.key].get()
            if field.kind == "bool":
                values[field.key] = bool(raw)
            elif field.kind == "choice":
                mapping = self._choice_maps.get(field.key, {})
                values[field.key] = mapping.get(str(raw), str(raw))
            else:
                values[field.key] = raw
        return values

    def _save(self) -> None:
        values = self._collect()
        errors: list[str] = []
        for field in FIELDS:
            try:
                values[field.key] = coerce(field, values[field.key])
            except ValueError as exc:
                errors.append(f"{field.label}: {exc}")
        if errors:
            messagebox.showerror("Ungültige Werte", "\n".join(errors), parent=self)
            return
        try:
            path = self.on_save(values)
        except Exception as exc:  # noqa: BLE001 - Fehler im Dialog zeigen
            messagebox.showerror("Speichern fehlgeschlagen", str(exc), parent=self)
            return
        self.saved_values = values
        self.saved_path = path
        self.destroy()

    def _cancel(self) -> None:
        self.destroy()


def _format_value(field: SettingField, value: Any) -> str:
    if value is None:
        return ""
    if field.kind == "int":
        try:
            return str(int(value))
        except (TypeError, ValueError):
            return str(value)
    if field.kind == "float":
        try:
            return f"{float(value):g}"
        except (TypeError, ValueError):
            return str(value)
    return str(value)
