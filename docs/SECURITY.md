# Security & Datenschutz

Smemo ist als **Local-First**-Anwendung gebaut: Es gibt keinen Cloud-Zwang, keine
Telemetrie und keine externen API-Aufrufe zur Laufzeit.

## 1. Netzwerk

| Aspekt | Umsetzung |
|---|---|
| Standard-Bindung | `SMEMO_HOST=127.0.0.1`, Compose mappt `127.0.0.1:8080:8080` und `127.0.0.1:11434:11434` |
| Container-intern | `0.0.0.0` **nur** innerhalb des Compose-Netzes; nach außen begrenzt das Port-Mapping auf Loopback |
| CORS | nicht aktiviert (keine `Access-Control-Allow-*`-Header) – Browser-Zugriff nur same-origin |
| API-Docs | standardmäßig aus (`SMEMO_ENABLE_DOCS=false`) |
| Remote-Zugriff | nur durch bewusstes Ändern der Bindings; dann zusätzlich Token setzen |

## 2. Authentifizierung

* `SMEMO_API_TOKEN` ist optional. Ist er gesetzt, verlangt jede `/api/*`-Route
  den Token als `X-API-Token`, `Authorization: Bearer …` oder HttpOnly-Cookie
  (`/api/auth/login`, `SameSite=Strict`, 12 h).
* Öffentlich bleiben nur `/api/health`, `/api/auth/status` und `/api/auth/login`.
* Vergleich mit `secrets.compare_digest` (kein Timing-Leak), Login drosselt Fehlversuche.
* Der Token steht **nie** im Code oder im Repo – nur in `.env`/Umgebungsvariablen.
  `.env` ist in `.gitignore`.

## 3. Datei- und Pfadsicherheit

* **Upload-Validierung**: Endungs-Allowlist (`SMEMO_ALLOWED_AUDIO_EXTENSIONS`) **und**
  Magic-Byte-Sniffing (RIFF/WAVE, fLaC, OggS, ftyp, ID3, MPEG-Frame-Sync, EBML, ASF, AIFF).
  Endung und Inhalt müssen zusammenpassen, sonst `400`.
* **Größenlimits**: `SMEMO_MAX_UPLOAD_MB` (Uploads) und `SMEMO_MAX_CHUNK_MB` (Live-Chunks).
* **Keine Nutzernamen als Pfad**: Dateien werden unter UUID-Namen gespeichert
  (`raw/<session>/upload.<ext>`, `raw/<session>/<track>.pcm`); der Originalname ist nur
  bereinigtes Metadatum (Verzeichnisse/Steuerzeichen entfernt, 160 Zeichen).
* **Path Traversal**: `Storage.resolve()` löst jeden DB-Pfad gegen `data/` auf und wirft,
  wenn das Ergebnis außerhalb liegt. Session-IDs werden per Regex validiert
  (`^[a-zA-Z0-9_-]{8,64}$`), bevor sie in Pfade fließen.
* **Atomare Uploads**: Schreiben in `*.part`, danach `replace()` – halbe Uploads
  hinterlassen keine gültig wirkenden Dateien.
* **Aufräumen**: Uploads/Decodes im Fehlerfall werden gelöscht; Capture-Sessions mit
  `SMEMO_CAPTURE_SESSION_TTL_MINUTES` automatisch beendet; `data/tmp` wird per TTL geleert;
  `DELETE /api/sessions/{id}` entfernt DB-Zeile + `raw/`, `work/`, `exports/`.
* **Kein Shell-Aufruf mit Nutzdaten**: ffmpeg wird mit fester Argumentliste und
  `-nostdin` gestartet (kein `shell=True`).

## 4. LLM / Datenabfluss

* Der Ollama-Client prüft die URL gegen eine Allowlist: Loopback, private IP-Bereiche,
  interne Container-Hostnamen (`ollama`), `host.docker.internal`.
* Öffentliche Hosts werden blockiert, solange `SMEMO_ALLOW_REMOTE_LLM=false` ist.
  Das ist das zentrale Sicherheitsnetz gegen versehentlichen Datenabfluss.
* **Zweiter Provider (OpenAI-kompatibel, z. B. OpenRouter):** gleiche Prüfung. Ein
  Remote-Endpunkt ist ausschließlich mit `SMEMO_ALLOW_REMOTE_LLM=true` nutzbar – dann
  verlassen Transkripte bewusst den Rechner (im UI/README dokumentiert). Der API-Key
  existiert nur als `SMEMO_REMOTE_LLM_API_KEY` in `.env`/Umgebung, wird nie geloggt und
  nur als `Authorization: Bearer`-Header gesendet. Default-Provider bleibt `local`.
* Transkripte werden vor dem LLM-Aufruf auf `SMEMO_TRANSCRIPT_MAX_CHARS` gekürzt
  (Standard 60.000 Zeichen), damit der Kontext nicht unbemerkt explodiert.

## 5. Container-Härtung

* Backend läuft als **non-root** (UID/GID 10001).
* `read_only: true` für das Container-Filesystem, Schreibzugriff nur auf
  `/data` (Bind-Mount), `/models` (Volume) und `/tmp` (tmpfs).
* `security_opt: no-new-privileges:true` für API und Ollama.
* Healthchecks für beide Dienste, `restart: unless-stopped`.
* Keine Ports außer den beiden Loopback-Mappings.

## 6. Web-UI

* Strikte CSP: `default-src 'self'; script-src 'self'; style-src 'self'; …`,
  `frame-ancestors 'none'` (kein Clickjacking), `base-uri 'none'`, `form-action 'self'`.
* Zusätzliche Header: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy: same-origin`,
  `Permissions-Policy` (Kamera/Mikro/Geo aus).
* Kein Inline-JavaScript, kein `eval`; LLM-Ausgaben werden clientseitig escaped und
  über einen restriktiven Markdown-Renderer dargestellt (kein rohes HTML aus Modellen).
* `innerHTML` wird nur für bereits escapte, eng begrenzte Markdown-Auszeichnung genutzt.

## 7. Datenhaltung

* Trennung: `data/raw` (Roh-Audio/PCM), `data/work` (16 kHz WAV), `data/exports`,
  `data/profiles` (nur `.npy`-Embeddings, keine Audios), `data/smemo.sqlite3`.
* Keine Audio- oder Transkriptdaten verlassen den Rechner.
* Löschen einer Session entfernt Audio, Transkript, Cluster und Analysen.
* Modelle liegen in `models/` (Bind-Mount, auf dem Host sichtbar): `sherpa/` für
  Diarization/Embeddings, `whisper/` für den faster-whisper-Cache.

## 8. Bewusste Grenzen (Prototyp)

* Keine Benutzerverwaltung/Rollen: ein Token = Vollzugriff (Einzelplatz-Annahme).
* Keine Verschlüsselung im Ruhezustand – BitLocker/FileVault/LUKS wird vorausgesetzt.
* SQLite ohne Mehrbenutzer-Transaktionen; ein Worker-Prozess.
* Live-Vorschau-Segmente sind ungenauer als die finale Transkription.
