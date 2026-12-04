"""Modernes Tk-Design für den Launcher.

Standard ist **Darkmode** (dunkelgrau). Mit ``SMEMO_GUI_THEME=light`` startet
der Launcher hell; ohne ``sv-ttk`` greift ein eigener Flat-Look in denselben Farben.
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk

Palette = dict[str, str]

# Darkmode-Palette (neutrales Dunkelgrau)
DARK_BG = "#1e1e1e"
DARK_CARD = "#252526"
DARK_FG = "#e8e8e8"
DARK_ACCENT = "#2563eb"  # dunkleres Blau -> weisse Schrift bleibt gut lesbar
DARK_DANGER = "#b23a3a"


def shade(color: str, factor: float) -> str:
    """Hex-Farbe aufhellen (factor > 0) oder abdunkeln (factor < 0)."""
    try:
        value = str(color).lstrip("#")
        if len(value) == 3:
            value = "".join(ch * 2 for ch in value)
        red, green, blue = (int(value[index : index + 2], 16) for index in (0, 2, 4))
    except (ValueError, TypeError):
        return "#2563eb"
    target = 255 if factor >= 0 else 0

    def mix(channel: int) -> int:
        return max(0, min(255, int(round(channel + (target - channel) * abs(factor)))))

    return f"#{mix(red):02x}{mix(green):02x}{mix(blue):02x}"


def _style_checkbutton(
    style: ttk.Style,
    name: str,
    *,
    background: str,
    foreground: str,
    box: str,
    border: str,
    disabled: str,
) -> None:
    """Checkbox sichtbar machen: Kästchen, Rahmen und Haken in beiden Zuständen.

    Wichtig: ``clam`` kennt **kein** ``indicatorcolor`` – den Haken färbt dort
    ``indicatorforeground``. Ohne diese Option blieb der Haken schwarz auf
    dunklem Grund, die Checkbox wirkte dadurch „nicht auswählbar“.
    """

    style.configure(name, background=background, foreground=foreground)
    try:
        supported = set(style.element_options("Checkbutton.indicator"))
    except tk.TclError:  # Theme ohne Indicator-Element (z. B. Bild-basiert)
        supported = set()
    wanted: dict[str, object] = {
        "indicatorbackground": box,
        "indicatorforeground": foreground,
        "indicatorsize": 14,
        "indicatormargin": (2, 1, 6, 1),
        "upperbordercolor": border,
        "lowerbordercolor": border,
    }
    for option, value in wanted.items():
        if option not in supported:
            continue
        try:
            style.configure(name, **{option: value})
        except tk.TclError:
            continue
    style.map(
        name,
        background=[("active", background)],
        foreground=[("disabled", disabled)],
    )


def _flat_theme(style: ttk.Style, *, dark: bool) -> None:
    background = DARK_BG if dark else "#f3f4f6"
    card = DARK_CARD if dark else "#ffffff"
    foreground = DARK_FG if dark else "#111827"
    accent = DARK_ACCENT
    danger = DARK_DANGER if dark else "#ef4444"
    if dark:
        field_bg = "#2d2d30"
        field_edge = "#4a4a50"
        tab_bg = "#2a2a2b"
    else:
        field_bg = "#ffffff"
        field_edge = "#d1d5db"
        tab_bg = "#e5e7eb"
    dim_foreground = shade(foreground, -0.25 if dark else 0.30)
    style.configure(".", background=background, foreground=foreground, font=("Segoe UI", 10))
    style.configure("TFrame", background=background)
    style.configure("TLabel", background=background, foreground=foreground)
    button_bg = shade(background, 0.10 if dark else -0.06)
    style.configure(
        "TButton",
        background=button_bg,
        foreground=foreground,
        padding=(10, 6),
        borderwidth=0,
        focusthickness=0,
    )
    style.map(
        "TButton",
        background=[
            ("active", shade(button_bg, 0.10)),
            ("pressed", shade(button_bg, -0.10)),
            ("disabled", shade(button_bg, 0.04)),
        ],
        foreground=[("disabled", shade(foreground, -0.45))],
    )
    style.configure(
        "Accent.TButton",
        background=accent,
        foreground="#ffffff",
        padding=(18, 10),
        borderwidth=0,
        focusthickness=0,
    )
    style.map(
        "Accent.TButton",
        background=[("active", shade(accent, -0.15)), ("disabled", shade(accent, 0.55))],
        foreground=[("disabled", "#e5e7eb")],
    )
    style.configure("Danger.TButton", background=danger, foreground="#ffffff", padding=(10, 6))
    style.map("Danger.TButton", background=[("active", shade(danger, -0.15)), ("disabled", shade(danger, 0.45))])

    # Eingabefelder/Comboboxen: dunkles Feld + helle Schrift (sonst weiss auf weiss)
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        style.configure(
            name,
            fieldbackground=field_bg,
            background=field_bg,
            foreground=foreground,
            bordercolor=field_edge,
            lightcolor=field_edge,
            darkcolor=field_edge,
            arrowcolor=foreground,
            padding=(6, 4),
        )
    style.map(
        "TEntry",
        fieldbackground=[("readonly", field_bg), ("disabled", shade(field_bg, 0.08))],
        foreground=[("disabled", dim_foreground)],
        selectbackground=[("!disabled", accent)],
        selectforeground=[("!disabled", "#ffffff")],
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", field_bg), ("disabled", shade(field_bg, 0.08))],
        foreground=[("readonly", foreground), ("disabled", dim_foreground)],
        background=[("active", field_bg), ("readonly", field_bg)],
        selectbackground=[("readonly", field_bg)],
        selectforeground=[("readonly", foreground)],
    )
    style.configure("TSpinbox", arrowsize=14)

    # Registerkarten (Notebook) im Settings-Dialog
    style.configure(
        "TNotebook",
        background=background,
        borderwidth=0,
        tabmargins=(2, 6, 2, 0),
    )
    style.configure(
        "TNotebook.Tab",
        background=tab_bg,
        foreground=shade(foreground, -0.30 if dark else 0.30),
        padding=(16, 7),
        borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[
            ("selected", card),
            ("active", shade(tab_bg, 0.12 if dark else -0.06)),
        ],
        foreground=[("selected", foreground), ("active", foreground)],
    )

    _style_checkbutton(
        style,
        "TCheckbutton",
        background=card,
        foreground=foreground,
        box=field_bg,
        border=field_edge,
        disabled=shade(foreground, -0.45),
    )
    style.configure(
        "Vertical.TScrollbar",
        background=shade(card, -0.10),
        troughcolor=background,
        bordercolor=background,
        arrowcolor=foreground,
    )


def _dark_titlebar(root: tk.Tk) -> None:
    """Dunkle Titelleiste unter Windows (best effort, ab Windows 10 1809)."""
    if os.name != "nt":
        return
    try:
        import ctypes

        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        enabled = ctypes.c_int(1)
        for attribute in (20, 19):  # 20 = aktuelle Konstante, 19 = ältere Builds
            dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(enabled), ctypes.sizeof(enabled)
            )
    except Exception:  # noqa: BLE001 - rein kosmetisch
        pass


def configure_theme(root: tk.Tk) -> Palette:
    style = ttk.Style(root)
    mode = os.environ.get("SMEMO_GUI_THEME", "").strip().lower() or "dark"
    dark = mode != "light"
    used = "Fallback"
    try:
        import sv_ttk  # type: ignore[import-not-found]

        sv_ttk.set_theme("dark" if dark else "light")
        used = "Sun Valley"
    except Exception:  # noqa: BLE001 - ohne Paket Flat-Design
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        _flat_theme(style, dark=dark)

    background = style.lookup("TFrame", "background") or (DARK_BG if dark else "#f3f4f6")
    foreground = style.lookup("TLabel", "foreground") or (DARK_FG if dark else "#111827")
    accent = style.lookup("Accent.TButton", "background") or DARK_ACCENT
    card = shade(background, 0.05 if dark else 0.55)
    edge = shade(background, 0.12 if dark else -0.08)
    muted = shade(foreground, -0.25 if dark else 0.30)
    style.configure("Card.TLabel", background=card, foreground=foreground)
    style.configure("Muted.TLabel", background=card, foreground=muted)
    field_bg = style.lookup("TEntry", "fieldbackground") or card
    field_edge = style.lookup("TEntry", "bordercolor") or edge
    _style_checkbutton(
        style,
        "Card.TCheckbutton",
        background=card,
        foreground=foreground,
        box=field_bg,
        border=field_edge,
        disabled=muted,
    )
    # Aufklapp-Liste der Comboboxen (Tk-Listbox, nicht per ttk-Style erreichbar).
    # Font als Tcl-Liste uebergeben: "Segoe UI 10" wuerde Tk beim Parsen zerlegen
    # ("expected integer but got UI") und das Aufklappen der Combobox verhindern.
    root.option_add("*TCombobox*Listbox.background", field_bg)
    root.option_add("*TCombobox*Listbox.foreground", foreground)
    root.option_add("*TCombobox*Listbox.selectBackground", accent)
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", ("Segoe UI", 10))
    try:
        root.configure(background=background)
    except tk.TclError:
        pass
    if dark:
        _dark_titlebar(root)
    return {
        "mode": mode,
        "theme": used,
        "bg": background,
        "card": card,
        "edge": edge,
        "fg": foreground,
        "muted": muted,
        "accent": accent,
        "ok": "#4ade80" if dark else "#15803d",
        "warn": "#fbbf24" if dark else "#b45309",
        "bad": "#f87171" if dark else "#b91c1c",
    }
