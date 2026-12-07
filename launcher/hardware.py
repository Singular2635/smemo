"""Hardware-Erkennung und Modellempfehlung für den Setup-Assistenten.

Der Assistent soll Anfängern die Modellwahl abnehmen: schwache Hardware → kleines
Whisper-Modell, starke Hardware (viel RAM / NVIDIA-GPU) → größeres Modell. Ermittelt
werden CPU-Kerne, Arbeitsspeicher und (best effort) die Grafikkarte.

Alles defensiv: fehlt eine Information, fällt die Empfehlung auf eine sichere Stufe
zurück. Ohne Fremdbibliotheken (`ctypes`/`/proc`/`sysctl`/`nvidia-smi`).
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

GIB = 1024**3


@dataclass(frozen=True, slots=True)
class HardwareProfile:
    """Erkannte Hardware (alle Werte best effort)."""

    platform: str
    cpu_cores: int = 1
    ram_gb: float = 0.0
    gpu_name: str = ""
    vram_gb: float = 0.0
    free_disk_gb: float = 0.0
    notes: tuple[str, ...] = field(default=())

    @property
    def has_nvidia(self) -> bool:
        return "nvidia" in (self.gpu_name or "").lower()

    @property
    def cuda_ready(self) -> bool:
        """NVIDIA-GPU mit genug Speicher für Whisper auf der GPU."""
        return self.has_nvidia and self.vram_gb >= 4.0

    def summary(self) -> str:
        parts = [self.platform, f"{self.cpu_cores} Kerne"]
        if self.ram_gb:
            parts.append(f"{self.ram_gb:.0f} GB RAM")
        if self.gpu_name:
            parts.append(
                f"GPU: {self.gpu_name}"
                + (f" ({self.vram_gb:.0f} GB VRAM)" if self.vram_gb else "")
            )
        else:
            parts.append("GPU: keine erkannt")
        if self.free_disk_gb:
            parts.append(f"{self.free_disk_gb:.0f} GB frei")
        return " · ".join(parts)


@dataclass(frozen=True, slots=True)
class ModelRecommendation:
    """Empfehlung für ``config.json`` – mit Alternativen."""

    label: str
    values: dict[str, object]
    reason: str
    alternatives: tuple[tuple[str, dict[str, object]], ...] = ()

    @property
    def whisper_model(self) -> str:
        return str(self.values.get("whisper_model", ""))


def _ram_gb() -> float:
    """Gesamter Arbeitsspeicher in GB (0.0, wenn unbekannt)."""
    try:
        if sys.platform == "win32":
            import ctypes

            class _MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = _MemoryStatus()
            status.dwLength = ctypes.sizeof(_MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return float(status.ullTotalPhys) / GIB
        elif sys.platform == "darwin":
            output = subprocess.run(
                ["sysctl", "-n", "hw.memsize"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return float(output.stdout.strip()) / GIB
        else:
            with open("/proc/meminfo", encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith("MemTotal:"):
                        return float(line.split()[1]) / (1024 * 1024)
    except Exception:  # noqa: BLE001 - Hardware-Abfrage ist optional
        return 0.0
    return 0.0


def _nvidia_gpu() -> tuple[str, float]:
    """(Name, VRAM in GB) der ersten NVIDIA-GPU – oder ``("", 0.0)``."""
    if shutil.which("nvidia-smi") is None:
        return "", 0.0
    try:
        output = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        first = (output.stdout or "").strip().splitlines()
        if not first:
            return "", 0.0
        name, _, memory = first[0].partition(",")
        return name.strip(), float(memory.strip() or 0) / 1024.0
    except Exception:  # noqa: BLE001
        return "", 0.0


def _windows_gpu() -> str:
    """GPU-Name über PowerShell (VRAM dort nicht zuverlässig)."""
    try:
        output = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_VideoController | "
                "Select-Object -First 1 -ExpandProperty Name)",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        text = (output.stdout or "").strip()
        return text.splitlines()[0] if text else ""
    except Exception:  # noqa: BLE001
        return ""


def _free_disk_gb(path: str) -> float:
    try:
        return float(shutil.disk_usage(path).free) / GIB
    except OSError:
        return 0.0


def detect(*, gpu: str | None = None, vram: float | None = None) -> HardwareProfile:
    """Hardware ermitteln (``gpu``/``vram`` sind für Tests injizierbar)."""
    notes: list[str] = []
    gpu_name = gpu if gpu is not None else ""
    vram_gb = vram if vram is not None else 0.0
    if gpu is None:
        gpu_name, vram_gb = _nvidia_gpu()
        if not gpu_name and sys.platform == "win32":
            gpu_name = _windows_gpu()
            if gpu_name:
                notes.append(
                    "VRAM über die Windows-Abfrage nicht ermittelbar – GPU wird "
                    "vorsichtig eingeschätzt."
                )
    ram = _ram_gb()
    if ram <= 0:
        notes.append("Arbeitsspeicher nicht ermittelbar – sichere Empfehlung gewählt.")
    return HardwareProfile(
        platform=platform.system() or sys.platform,
        cpu_cores=int(os.cpu_count() or 1),
        ram_gb=round(ram, 1),
        gpu_name=gpu_name,
        vram_gb=round(float(vram_gb), 1),
        free_disk_gb=round(_free_disk_gb(os.getcwd()), 1),
        notes=tuple(notes),
    )


MODEL_ORDER = ("tiny", "base", "small", "medium", "large-v3")


def _ollama_model(ram_gb: float) -> str:
    """Lokales LLM passend zum Arbeitsspeicher (Ollama-Tag)."""
    if ram_gb >= 16:
        return "llama3.1:8b"
    if ram_gb >= 8:
        return "llama3.2:3b"
    return "llama3.2:1b"


def _values_for(model: str, profile: HardwareProfile) -> dict[str, object]:
    """``config.json``-Werte für ein Whisper-Modell auf dieser Hardware."""
    if profile.cuda_ready:
        device = "cuda"
        compute = "float16" if model in {"medium", "large-v3"} else "int8_float16"
    else:
        device, compute = "cpu", "int8"
    return {
        "whisper_model": model,
        "whisper_device": device,
        "whisper_compute_type": compute,
        "ollama_model": _ollama_model(profile.ram_gb),
    }


def _primary_model(profile: HardwareProfile) -> tuple[str, str]:
    """(Modell, Begründung) nach VRAM bzw. RAM."""
    if profile.cuda_ready:
        vram = profile.vram_gb
        if vram >= 10:
            return "large-v3", f"NVIDIA-GPU mit {vram:.0f} GB VRAM trägt auch das größte Modell."
        if vram >= 6:
            return "medium", f"NVIDIA-GPU mit {vram:.0f} GB VRAM – medium läuft flüssig."
        return "small", f"NVIDIA-GPU mit {vram:.0f} GB VRAM – small bleibt sicher."
    ram = profile.ram_gb
    if ram >= 32:
        return "medium", f"{ram:.0f} GB RAM – medium ist ohne GPU gut machbar."
    if ram >= 16:
        return "small", f"{ram:.0f} GB RAM – small ist der beste Kompromiss."
    if ram >= 8:
        return "base", f"{ram:.0f} GB RAM – base bleibt flüssig."
    return "tiny", "Wenig Arbeitsspeicher – tiny ist die sichere Wahl."


def recommend(profile: HardwareProfile) -> ModelRecommendation:
    """Whisper-/Ollama-Modell empfehlen – inklusive Alternativen."""
    model, reason = _primary_model(profile)
    values = _values_for(model, profile)
    index = MODEL_ORDER.index(model)
    alternatives: list[tuple[str, dict[str, object]]] = []
    if index > 0:
        smaller = MODEL_ORDER[index - 1]
        alternatives.append(
            (f"Schneller, weniger Speicher: {smaller}", _values_for(smaller, profile))
        )
    if index + 1 < len(MODEL_ORDER):
        larger = MODEL_ORDER[index + 1]
        alternatives.append(
            (f"Genauer, langsamer: {larger}", _values_for(larger, profile))
        )
    device = str(values["whisper_device"])
    return ModelRecommendation(
        label=f"{model} ({device.upper()})",
        values=values,
        reason=reason,
        alternatives=tuple(alternatives),
    )


__all__ = [
    "MODEL_ORDER",
    "GIB",
    "HardwareProfile",
    "ModelRecommendation",
    "detect",
    "recommend",
]
