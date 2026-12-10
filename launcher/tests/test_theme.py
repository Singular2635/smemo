"""Tests für Theme (Kontrast) und die Aufklappliste der Comboboxen."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# CI ohne Tk (z. B. Ubuntu ohne python3-tk): Modul sauber überspringen statt
# die Collection mit einem ImportError abzubrechen.
tk = pytest.importorskip("tkinter", reason="Tkinter fehlt in dieser Umgebung")
ttk = pytest.importorskip("tkinter.ttk", reason="Tkinter/ttk fehlt in dieser Umgebung")

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from launcher.settings import DEFAULTS  # noqa: E402
from launcher.settings_dialog import SettingsDialog  # noqa: E402
from launcher.theme import configure_theme  # noqa: E402

MODES = ("dark", "light")
MIN_CONTRAST = 4.5
CONTRAST_PAIRS = (
    ("bg", "fg"),
    ("card", "fg"),
    ("bg", "muted"),
    ("card", "muted"),
    ("accent", "#ffffff"),
    ("bg", "ok"),
    ("bg", "warn"),
    ("bg", "bad"),
)


def _new_root() -> tk.Tk:
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # z. B. ohne Display in CI
        pytest.skip(f"kein Tk-Display verfügbar: {exc}")
    root.withdraw()
    return root


def _relative_luminance(color: str) -> float:
    value = color.lstrip("#")
    channels: list[float] = []
    for index in (0, 2, 4):
        channel = int(value[index : index + 2], 16) / 255
        channels.append(
            channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4
        )
    red, green, blue = channels
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(first: str, second: str) -> float:
    lighter, darker = sorted(
        (_relative_luminance(first), _relative_luminance(second)), reverse=True
    )
    return (lighter + 0.05) / (darker + 0.05)


def _find_comboboxes(widget: tk.Misc) -> list[ttk.Combobox]:
    found: list[ttk.Combobox] = []
    for child in widget.winfo_children():
        if isinstance(child, ttk.Combobox):
            found.append(child)
        found.extend(_find_comboboxes(child))
    return found


def _post_status(combo: ttk.Combobox) -> tuple[bool, str]:
    """``ttk::combobox::Post`` ausführen und Erfolg samt Fehlertext zurückgeben."""
    script = (
        "if {[catch {ttk::combobox::Post " + combo._w + "} err]} "
        '{list 0 $err} else {list 1 ok}'
    )
    status, message = combo.tk.splitlist(combo.tk.eval(script))
    return status == "1", str(message)


@pytest.mark.parametrize("mode", MODES)
def test_palette_has_enough_contrast(monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    monkeypatch.setenv("SMEMO_GUI_THEME", mode)
    root = _new_root()
    try:
        palette = configure_theme(root)
    finally:
        root.destroy()

    for first, second in CONTRAST_PAIRS:
        first_color = palette[first]
        second_color = palette.get(second, second)
        ratio = contrast_ratio(first_color, second_color)
        assert ratio >= MIN_CONTRAST, f"{mode}: {first}/{second} nur {ratio:.2f}:1"


@pytest.mark.parametrize("mode", MODES)
def test_combobox_popdown_opens(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Regression: ``*TCombobox*Listbox.font`` zerlegte "Segoe UI 10" in Liste + Zahl.

    Dadurch scheiterte ``ttk::combobox::Post`` mit ``expected integer but got "UI"``
    und kein Dropdown öffnete sich – auch bei aktivem Grab des Dialogs.
    """
    monkeypatch.setenv("SMEMO_GUI_THEME", mode)
    root = _new_root()
    dialog: SettingsDialog | None = None
    try:
        palette = configure_theme(root)
        dialog = SettingsDialog(
            root, colors=palette, values=dict(DEFAULTS), on_save=lambda values: None
        )
        root.update()
        combos = _find_comboboxes(dialog)
        assert combos, "Einstellungsdialog enthält keine Comboboxen"

        for combo in combos:
            ok, message = _post_status(combo)
            assert ok, message
            popdown = combo._w + ".popdown"
            assert int(combo.tk.call("winfo", "ismapped", popdown)) == 1, (
                "Aufklappliste ist nicht sichtbar"
            )
            combo.tk.call("ttk::combobox::Unpost", combo._w)
    finally:
        if dialog is not None:
            dialog.destroy()
        root.destroy()


@pytest.mark.parametrize("mode", MODES)
def test_checkbutton_indicator_is_visible(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Regression: ``clam`` färbt den Haken über ``indicatorforeground``.

    Fehlte diese Option, blieb der Haken schwarz auf dunklem Grund – die Checkbox
    wirkte im Launcher „nicht auswählbar“.
    """

    monkeypatch.setenv("SMEMO_GUI_THEME", mode)
    root = _new_root()
    try:
        configure_theme(root)
        style = ttk.Style(root)
        try:
            options = set(style.element_options("Checkbutton.indicator"))
        except tk.TclError:
            pytest.skip("Theme ohne Indicator-Element")
        if not {"indicatorbackground", "indicatorforeground"} <= options:
            pytest.skip("Theme zeichnet den Indikator über Bilder (z. B. sv-ttk)")
        box = style.lookup("Card.TCheckbutton", "indicatorbackground")
        mark = style.lookup("Card.TCheckbutton", "indicatorforeground")
        assert box and mark, "Indikator-Farben fehlen (Haken bleibt unsichtbar)"
        ratio = contrast_ratio(box, mark)
        assert ratio >= MIN_CONTRAST, f"{mode}: Haken/Kästchen nur {ratio:.2f}:1"
    finally:
        root.destroy()


@pytest.mark.parametrize("mode", MODES)
def test_checkbutton_toggles_on_click(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Klick auf Kästchen **und** Text muss die Checkbox umschalten."""

    monkeypatch.setenv("SMEMO_GUI_THEME", mode)
    root = _new_root()
    try:
        palette = configure_theme(root)
        root.deiconify()
        root.geometry("320x120+80+80")
        frame = tk.Frame(root, background=palette["card"])
        frame.pack(fill="x", padx=8, pady=8)
        var = tk.BooleanVar(value=False)
        check = ttk.Checkbutton(
            frame, text="Test", variable=var, style="Card.TCheckbutton"
        )
        check.pack(side="left")
        root.update()
        height = check.winfo_height()
        assert height > 1
        for x in (8, max(1, check.winfo_width() - 10)):
            var.set(False)
            root.update()
            check.event_generate("<Button-1>", x=x, y=height // 2)
            check.event_generate("<ButtonRelease-1>", x=x, y=height // 2)
            root.update()
            assert bool(var.get()) is True, f"Klick bei x={x} hat nicht umgeschaltet"
    finally:
        root.destroy()