"""Interfaces für Audioquellen (Mikrofon, Loopback, Datei)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import numpy as np


@dataclass(slots=True)
class DeviceInfo:
    id: str
    name: str
    is_loopback: bool = False


@runtime_checkable
class CaptureStream(Protocol):
    def read(self, frames: int) -> np.ndarray:
        """Blockierend ``frames`` Samples als mono float32 liefern."""

    def close(self) -> None: ...


@runtime_checkable
class CaptureBackend(Protocol):
    name: str

    @staticmethod
    def availability() -> tuple[bool, str]:
        """Ist das Backend nutzbar? (Import ok, Geräte vorhanden)"""

    def list_devices(self) -> list[DeviceInfo]: ...

    def open(
        self,
        *,
        device_id: str | None,
        samplerate: int,
        channels: int,
        loopback: bool,
    ) -> CaptureStream: ...


class MixedStream:
    """Mischt zwei Streams (Mikro + System) blockweise zu einem Mono-Signal."""

    def __init__(self, primary: CaptureStream, secondary: CaptureStream) -> None:
        self._primary = primary
        self._secondary = secondary

    def read(self, frames: int) -> np.ndarray:
        left = self._primary.read(frames)
        right = self._secondary.read(frames)
        length = min(left.size, right.size)
        if length == 0:
            return np.zeros(0, dtype=np.float32)
        mixed = (left[:length] + right[:length]) * 0.5
        return np.ascontiguousarray(mixed, dtype=np.float32)

    def close(self) -> None:
        for stream in (self._primary, self._secondary):
            try:
                stream.close()
            except Exception:  # noqa: BLE001 - Aufräumen darf nicht werfen
                pass
