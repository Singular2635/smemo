"""HTTP-Client für die lokale Smemo-API (Token, Chunk-Upload, Datei-Upload)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import httpx


class SmemoApiError(RuntimeError):
    """Antwort des Backends war ein Fehler."""


class SmemoApiClient:
    def __init__(
        self,
        base_url: str,
        token: str | None = None,
        *,
        timeout: float = 60.0,
        session: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = (token if token is not None else os.environ.get("SMEMO_TOKEN", "")).strip()
        self._owns_client = session is None
        self._client = session or httpx.Client(
            base_url=self.base_url, timeout=httpx.Timeout(timeout, connect=10.0)
        )

    # -- intern --------------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        return {"X-API-Token": self.token} if self.token else {}

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = {**self._headers(), **kwargs.pop("headers", {})}
        try:
            response = self._client.request(method, path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise SmemoApiError(f"Backend nicht erreichbar ({self.base_url}): {exc}") from exc
        if response.status_code >= 400:
            detail = ""
            try:
                payload = response.json()
                detail = str(payload.get("detail") or payload)
            except ValueError:
                detail = response.text[:300]
            raise SmemoApiError(f"{method} {path} -> {response.status_code}: {detail}")
        return response

    # -- API -----------------------------------------------------------------
    def health(self) -> dict[str, Any]:
        return self._request("GET", "/api/health").json()

    def create_capture(
        self,
        *,
        title: str,
        source: str,
        live: bool,
        language: str = "",
        speakers: int = 0,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/capture/sessions",
            json={
                "title": title,
                "source": source,
                "live": live,
                "language": language,
                "speakers": max(0, int(speakers or 0)),
            },
        ).json()

    def upload_chunk(
        self,
        session_id: str,
        track_id: str,
        seq: int,
        payload: bytes,
        *,
        retries: int = 3,
    ) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                return self._request(
                    "POST",
                    f"/api/capture/sessions/{session_id}/chunks",
                    params={"track": track_id, "seq": seq},
                    content=payload,
                    headers={"Content-Type": "application/octet-stream"},
                ).json()
            except SmemoApiError as exc:
                last_error = exc
                if attempt >= retries:
                    break
                time.sleep(0.4 * attempt)
        raise SmemoApiError(f"Chunk {seq} konnte nicht hochgeladen werden: {last_error}")

    def finish(self, session_id: str) -> dict[str, Any]:
        return self._request("POST", f"/api/capture/sessions/{session_id}/finish").json()

    def abort(self, session_id: str) -> None:
        self._request("POST", f"/api/capture/sessions/{session_id}/abort")

    def get_session(self, session_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/sessions/{session_id}").json()

    def list_sessions(self) -> list[dict[str, Any]]:
        return self._request("GET", "/api/sessions").json().get("sessions", [])

    def upload_file(
        self,
        path: Path,
        *,
        title: str = "",
        language: str = "",
        auto_analyze: bool = False,
        speakers: int = 0,
    ) -> dict[str, Any]:
        path = Path(path)
        if not path.is_file():
            raise SmemoApiError(f"Datei nicht gefunden: {path}")
        with path.open("rb") as handle:
            files = {"file": (path.name, handle, "application/octet-stream")}
            data = {"title": title, "language": language}
            data["auto_analyze"] = "true" if auto_analyze else "false"
            data["speakers"] = str(max(0, int(speakers or 0)))
            return self._request("POST", "/api/sessions", files=files, data=data).json()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "SmemoApiClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
