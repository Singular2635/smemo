"""Modernes Tk-Design für den Launcher (Sun Valley, sonst eigener Flat-Look)."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk

Palette = dict[str, str]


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


def _flat_theme(style: ttk.Style, *, dark: bool) -> None:
    background = "#111827" if dark else "#f3f4f6"
    card = "#1f2937" if dark else "#ffffff"
    foreground = "#e5e7eb" if dark else "#111827"
    accent = "#3b82f6"
    style.configure(".", background=background, foreground=foreground, font=("Segoe UI", 10))
    style.configure("TFrame", background=background)
    style.configure("TLabel", background=background, foreground=foreground)
    style.configure("TButton", padding=(10, 6), borderwidth=0)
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
    style.configure("Danger.TButton", background="#ef4444", foreground="#ffffff", padding=(10, 6))
    style.map("Danger.TButton", background=[("active", "#dc2626"), ("disabled", "#fca5a5")])
    style.configure("TCheckbutton", background=card, foreground=foreground)
    style.configure("Vertical.TScrollbar", background=background)


def configure_theme(root: tk.Tk) -> Palette:
    style = ttk.Style(root)
    mode = os.environ.get("SMEMO_GUI_THEME", "").strip().lower() or "light"
    dark = mode == "dark"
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

    background = style.lookup("TFrame", "background") or ("#1c1c1c" if dark else "#f3f4f6")
    foreground = style.lookup("TLabel", "foreground") or ("#e5e7eb" if dark else "#111827")
    accent = style.lookup("Accent.TButton", "background") or "#2563eb"
    card = shade(background, -0.06 if dark else 0.55)
    edge = shade(background, 0.12 if dark else -0.08)
    muted = shade(foreground, -0.35 if dark else 0.45)
    style.configure("Card.TLabel", background=card, foreground=foreground)
    style.configure("Muted.TLabel", background=card, foreground=muted)
    style.configure("Card.TCheckbutton", background=card, foreground=foreground)
    style.map("Card.TCheckbutton", background=[("active", card)])
    try:
        root.configure(background=background)
    except tk.TclError:
        pass
    return {
        "mode": mode,
        "theme": used,
        "bg": background,
        "card": card,
        "edge": edge,
        "fg": foreground,
        "muted": muted,
        "accent": accent,
        "ok": "#22c55e",
        "warn": "#f59e0b",
        "bad": "#ef4444",
    }
