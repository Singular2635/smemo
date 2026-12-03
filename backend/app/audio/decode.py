"""Dekodierung beliebiger Audio-Formate nach 16 kHz mono WAV.

Reihenfolge:
1. ``ffmpeg`` (bevorzugt – deckt MP3/M4A/OGG/WebM/WMA ab, im Docker-Image enthalten)
2. ``soundfile``/libsndfile (WAV, FLAC, OGG, MP3)
3. ``wave`` (reines PCM-WAV) – damit die Testsuite ohne Zusatz-Tools läuft
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..config import Settings
from .wav import SAMPLE_RATE, load_mono_16k, read_audio, resample_linear, write_wav


class DecodeError(RuntimeError):
    """Dekodierung fehlgeschlagen (unbekanntes Format, defekte Datei, ffmpeg-Fehler)."""


@dataclass(slots=True)
class DecodeResult:
    path: Path
    sample_rate: int
    duration_ms: int
    decoder: str


def ffmpeg_available(settings: Settings) -> bool:
    return shutil.which(settings.ffmpeg_binary) is not None


def _run_ffmpeg(source: Path, destination: Path, settings: Settings, timeout: float = 3600.0) -> None:
    command = [
        settings.ffmpeg_binary,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-c:a",
        "pcm_s16le",
        str(destination),
    ]
    try:
        completed = subprocess.run(  # noqa: S603 - feste Argumentliste, kein Shell
            command,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise DecodeError("ffmpeg wurde nicht gefunden.") from exc
    except subprocess.TimeoutExpired as exc:
        raise DecodeError("Zeitüberschreitung bei der Audio-Konvertierung.") from exc
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", "replace").strip()[-500:]
        raise DecodeError(f"ffmpeg konnte die Datei nicht dekodieren: {message}")


def decode_to_wav16k(source: Path, destination: Path, settings: Settings) -> DecodeResult:
    """Erzeugt aus einer beliebigen Audiodatei ein 16 kHz mono WAV."""
    source = Path(source)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    if ffmpeg_available(settings):
        _run_ffmpeg(source, destination, settings)
        samples, rate = read_audio(destination)
        return DecodeResult(
            path=destination,
            sample_rate=rate,
            duration_ms=int(round(samples.size * 1000 / max(1, rate))),
            decoder="ffmpeg",
        )

    try:
        samples, rate = read_audio(source)
    except ValueError as exc:
        raise DecodeError(
            "Kein ffmpeg verfügbar und das Format ist nicht lesbar. "
            "Bitte ffmpeg installieren (oder Container nutzen)."
        ) from exc

    mono = resample_linear(samples, rate, SAMPLE_RATE)
    write_wav(destination, mono, SAMPLE_RATE)
    return DecodeResult(
        path=destination,
        sample_rate=SAMPLE_RATE,
        duration_ms=int(round(mono.size * 1000 / SAMPLE_RATE)),
        decoder="soundfile" if source.suffix.lower() not in {".wav", ".wave"} else "wave",
    )


def decode_for_engine(path: Path) -> tuple[object, int]:
    """Bequemer Zugriff für Engines/Testdoubles: 16 kHz mono float32 laden."""
    samples = load_mono_16k(path)
    return samples, SAMPLE_RATE
