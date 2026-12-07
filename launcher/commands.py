"""Befehle ausführen und Ausgaben zeilenweise weitergeben."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .paths import WINDOWS, project_root

OutputSink = Callable[[str], None]


@dataclass(slots=True)
class CommandResult:
    command: tuple[str, ...]
    returncode: int
    output: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def text(self) -> str:
        return "\n".join(self.output)


class CommandRunner:
    """Führt Befehle aus und streamt jede Zeile an ``on_output``."""

    def __init__(self, on_output: OutputSink | None = None) -> None:
        self.on_output = on_output or (lambda _line: None)

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        timeout: float | None = None,
        check: bool = False,
        stdin: int | None = None,
    ) -> CommandResult:
        argv = tuple(str(part) for part in command)
        self.on_output("$ " + " ".join(argv))
        merged_env = {**os.environ, **(env or {})}
        creationflags = 0
        if WINDOWS:
            # Kein zusätzliches Konsolenfenster für Unterprozesse.
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            process = subprocess.Popen(
                list(argv),
                cwd=str(cwd or project_root()),
                env=merged_env,
                stdin=stdin,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creationflags,
            )
        except FileNotFoundError:
            message = f"Befehl nicht gefunden: {argv[0]}"
            self.on_output(message)
            if check:
                raise RuntimeError(message) from None
            return CommandResult(argv, 127, [message])
        except OSError as exc:
            message = f"Befehl konnte nicht gestartet werden: {exc}"
            self.on_output(message)
            if check:
                raise RuntimeError(message) from None
            return CommandResult(argv, 126, [message])

        lines: list[str] = []
        assert process.stdout is not None
        try:
            for line in process.stdout:
                text = line.rstrip("\r\n")
                lines.append(text)
                if text:
                    self.on_output("  " + text)
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            lines.append(f"Zeitüberschreitung nach {timeout} s")
            self.on_output(lines[-1])
        finally:
            process.stdout.close()

        return CommandResult(argv, int(process.returncode or 0), lines)


def run_capture(
    command: Sequence[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> CommandResult:
    """Befehl ohne Live-Ausgabe (für kurze Prüfungen wie ``docker info``).

    ``stdin`` zeigt auf ``/dev/null``: ein Befehl, der nach einem Passwort fragen
    würde (``sudo``, ``sg``), bekommt sofort EOF und blockiert nicht.
    """
    collector = CommandRunner(on_output=lambda _line: None)
    return collector.run(
        command, cwd=cwd, env=env, timeout=timeout, stdin=subprocess.DEVNULL
    )
