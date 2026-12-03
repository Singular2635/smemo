"""Zentrale Konfiguration.

Alle Werte kommen aus Umgebungsvariablen mit Prefix ``SMEMO_`` oder aus einer
``.env``-Datei. Es gibt bewusst **keine** hartcodierten Secrets.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

__version__ = "0.3.0"

DEFAULT_AUDIO_EXTENSIONS: tuple[str, ...] = (
    "wav",
    "mp3",
    "m4a",
    "flac",
    "ogg",
    "oga",
    "opus",
    "webm",
    "aac",
    "wma",
    "mp4",
    "aiff",
)


def _empty_to_none(value: object) -> object:
    if isinstance(value, str) and not value.strip():
        return None
    return value


class Settings(BaseSettings):
    """Laufzeitkonfiguration (einmal pro Prozess ausgewertet)."""

    model_config = SettingsConfigDict(
        env_prefix="SMEMO_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Netzwerk -----------------------------------------------------------
    host: str = "127.0.0.1"
    port: int = 8080
    api_token: str = ""
    enable_docs: bool = False

    # --- Storage ------------------------------------------------------------
    data_dir: Path = Path("data")
    models_dir: Path = Path("models")
    max_upload_mb: int = 500
    max_chunk_mb: int = 8
    allowed_audio_extensions: str = ",".join(DEFAULT_AUDIO_EXTENSIONS)
    capture_session_ttl_minutes: int = 180
    temp_ttl_minutes: int = 60
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"

    # --- Speech-to-Text -----------------------------------------------------
    stt_engine: str = "faster_whisper"  # faster_whisper | mock
    whisper_model: str = "small"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    whisper_language: str = ""
    whisper_beam_size: int = 1
    whisper_download_root: Path | None = None

    # --- Sprechererkennung --------------------------------------------------
    diarization_engine: str = "sherpa_onnx"  # sherpa_onnx | none | mock
    diarization_model_dir: Path | None = None
    diarization_num_speakers: int = -1
    diarization_threshold: float = 0.5
    speaker_match_threshold: float = 0.62
    # Cluster mit ähnlichen Embeddings werden zu einer Person zusammengeführt
    # (gleiche Stimme in mehreren Abschnitten/Spuren -> ein Sprecher).
    speaker_merge_threshold: float = 0.72
    # Sehr kurze Cluster (Räuspern, einzelnes Wort) werden dem zeitlich nächsten
    # Sprecher derselben Spur zugeschlagen.
    min_speaker_segment_ms: int = 800
    owner_label: str = "Ich"

    # --- LLM ----------------------------------------------------------------
    llm_backend: str = "ollama"  # ollama | openai | mock (Default-Provider-Typ)
    llm_provider: str = "local"  # Name des Standard-Providers
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.1:8b"
    ollama_timeout_seconds: float = 300.0
    ollama_num_ctx: int = 8192
    ollama_temperature: float = 0.2
    # Zweiter, OpenAI-kompatibler Provider (z. B. OpenRouter, LM Studio, vLLM).
    # API-Key ausschließlich über Umgebung/.env – nie im Code.
    remote_llm_url: str = ""
    remote_llm_model: str = ""
    remote_llm_api_key: str = ""
    remote_llm_name: str = "remote"
    remote_llm_timeout_seconds: float = 180.0
    allow_remote_llm: bool = False
    auto_analyze_template: str = ""
    transcript_max_chars: int = 60_000

    # --- Betrieb ------------------------------------------------------------
    log_level: str = "INFO"
    mock_pipeline: bool = False

    # --- Validierung --------------------------------------------------------
    @field_validator("whisper_download_root", "diarization_model_dir", mode="before")
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        return _empty_to_none(value)

    @field_validator("stt_engine", "diarization_engine", "llm_backend")
    @classmethod
    def _normalize_engine_name(cls, value: str) -> str:
        return value.strip().lower()

    # --- Abgeleitete Pfade --------------------------------------------------
    @property
    def data_root(self) -> Path:
        return Path(self.data_dir).expanduser()

    @property
    def models_root(self) -> Path:
        return Path(self.models_dir).expanduser()

    @property
    def raw_dir(self) -> Path:
        return self.data_root / "raw"

    @property
    def work_dir(self) -> Path:
        return self.data_root / "work"

    @property
    def exports_root(self) -> Path:
        return self.data_root / "exports"

    @property
    def profiles_dir(self) -> Path:
        return self.data_root / "profiles"

    @property
    def tmp_dir(self) -> Path:
        return self.data_root / "tmp"

    @property
    def db_path(self) -> Path:
        return self.data_root / "smemo.sqlite3"

    @property
    def whisper_dir(self) -> Path:
        if self.whisper_download_root:
            return Path(self.whisper_download_root).expanduser()
        return self.models_root / "whisper"

    @property
    def diarization_dir(self) -> Path:
        if self.diarization_model_dir:
            return Path(self.diarization_model_dir).expanduser()
        return self.models_root / "sherpa"

    @property
    def ollama_base_url(self) -> str:
        return self.ollama_url.rstrip("/")

    @property
    def remote_llm_base_url(self) -> str:
        return self.remote_llm_url.rstrip("/")

    @property
    def remote_llm_enabled(self) -> bool:
        return bool(self.remote_llm_url.strip())

    @property
    def max_upload_bytes(self) -> int:
        return max(1, self.max_upload_mb) * 1024 * 1024

    @property
    def max_chunk_bytes(self) -> int:
        return max(1, self.max_chunk_mb) * 1024 * 1024

    @property
    def audio_extensions(self) -> frozenset[str]:
        return frozenset(
            ext.strip().lower().lstrip(".")
            for ext in self.allowed_audio_extensions.split(",")
            if ext.strip()
        )

    @property
    def token_required(self) -> bool:
        return bool(self.api_token.strip())

    def ensure_directories(self) -> None:
        for directory in (
            self.data_root,
            self.raw_dir,
            self.work_dir,
            self.exports_root,
            self.profiles_dir,
            self.tmp_dir,
            self.models_root,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
