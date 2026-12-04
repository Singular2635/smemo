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

**Zwei Betriebsarten** (`SMEMO_MULTI_USER`):

* **Benutzerkonten (Standard):** Anmeldung mit Benutzername + Passwort.
  * Passwörter als **Argon2id**-Hash (`m=64 MiB, t=3, p=2`, PHC-String) – nie
    verschlüsselt, nie im Klartext, nie im Log.
  * Anmelde-Sitzung = zufälliges Token; in der DB liegt nur sein **SHA-256-Hash**
    (`auth_sessions`). Transport als **HttpOnly-Cookie** (Browser, `SameSite=Strict`)
    oder `Authorization: Bearer` (App/CLI).
  * **CSRF**: Für Cookie-Anmeldungen verlangen schreibende Anfragen zusätzlich den
    Header `X-CSRF-Token` (Double-Submit, Wert im lesbaren `smemo_csrf`-Cookie).
  * Sperre nach 5 Fehlversuchen (10 min), konstante Antwortzeit bei unbekanntem
    Benutzernamen, Audit-/Login-Zeitstempel in der DB.
  * **Rollen**: `admin` (verwaltet Benutzer + sieht alle Aufnahmen) und `user`
    (sieht **nur eigene** Sessions, serverseitig erzwungen).
  * Beim ersten Start wird `admin` angelegt: Standard-Login **`admin` / `admin`**
    (kein Zwangswechsel). `SMEMO_ADMIN_INITIAL_PASSWORD` überschreibt das Passwort
    vor dem ersten Start. Das Standard-Passwort nach dem ersten Login ändern
    (`/users`) oder per `scripts/set_password.py`.
* **Shared-Token (`SMEMO_MULTI_USER=false`):** wie bisher ein Token für alles
  (Altbetrieb/Tests). Der Token bleibt im Benutzermodus als **Break-Glass-Zugang**
  (Admin) gültig.

**2a-2. Zugangs-Token (Gate) im Mehrbenutzer-Betrieb**

* `SMEMO_API_TOKEN` ist der **Zugangs-Token**: `/`, `/login`, `/users`,
  `/sessions/*`, `/settings` leiten ohne gültigen Token auf `/gate?next=…` um.
* `POST /api/auth/gate` prüft den Token und setzt `smemo_gate` (HttpOnly,
  SameSite=strict) mit dem **SHA-256-Digest** – der Token selbst liegt nie im Cookie.
* `POST /api/auth/login` antwortet ohne Gate mit `403` („Zugangs-Token erforderlich“).
* Das Gate-Cookie allein gewährt **keinen** Datenzugriff: alle `/api/*`-Routen
  verlangen weiterhin eine Benutzer-Sitzung (oder den Token-Header als Break-Glass
  für CLI/Recorder) → ohne Login `401`.
* Ohne konfigurierten Token (`token_required=false`) bleibt der Zugang wie bisher offen.

Details: `backend/app/auth.py`, `backend/app/api/routes_users.py`, `security.py`.

## 2b. Verschlüsselung (Stand: Stufe 2)

Implementiert (`backend/app/crypto/`, `backend/app/vault.py`):

* **Master-Key** (32 Byte) außerhalb der DB: `<data>/keys/master.key` (0600) oder
  Docker-Secret über `SMEMO_MASTER_KEY_FILE`. Er wird beim ersten Start erzeugt
  und **einmalig als Warnung geloggt** – ohne ihn sind verschlüsselte Dateien verloren.
* **Schlüsselhierarchie:** `Master-Key → HKDF-SHA256 → KEK → DEK je Benutzer`
  (AES-256-GCM, AAD = `user:<id>:dek`). Der verpackte DEK liegt in
  `users.dek_wrapped`; das Klartext-Passwort ist daran **nicht** beteiligt.
* **Feld-Sealing** (`crypto/sealing.py`): AES-256-GCM mit kontextgebundener AAD
  (`tabelle:<id>:spalte`); Klartext-Altbestand wird weiterhin gelesen.
* **Datei-Verschlüsselung (Stufe 2, `crypto/files.py`)**: Audio (`upload.*`,
  `*.pcm`, `*.wav`, `mix.wav`) und Sprecher-Embeddings (`*.npy`) liegen als
  **AES-256-GCM-Ciphertext** auf der Platte.
  * Format: `SMEMOENC1` + JSON-Header + Chunks (1 MiB; Nonce je Chunk,
    AAD = `file:<relativer Pfad>#<chunk>` → erkennt Vertauschen/Manipulation).
  * Schlüssel: `Master-Key → HKDF(info="smemo/files/v1")` (`Keyring.file_key`),
    damit Pipeline, Wiedergabe und Aufräumen ihn ohne Benutzer-Passwort nutzen.
  * Lesen/Wiedergabe/Verarbeitung entschlüsseln transparent nach `data/tmp/`
    (Klartext-Kopien werden vom Wartungslauf gemäß `temp_ttl_minutes` entfernt).
  * Abschaltbar über `encrypt_files=false` (config.json/`SMEMO_ENCRYPT_FILES`).
    Bestehende Klartext-Dateien bleiben lesbar.
  * Bestand migrieren: `python scripts/encrypt_files.py`
    (idempotent, Dienst vorher stoppen).
* Passwort-Reset verändert nur den Passwort-Hash – der DEK bleibt nutzbar
  (Admin kann Daten weiterhin lesen; bewusste „Escrow“-Variante).

**Noch im Klartext** (Stufe 3, vorbereitet): sensible DB-Felder (Transkript-Texte,
Analysen, Sprecher-Labels) – der Code dafür existiert (`sealing.py`), ist aber
noch nicht an die Repository-Schreibpfade angeschlossen.

**Wenn der Master-Key fehlt/verloren geht**

* Ein neuer Key wird beim Start automatisch erzeugt (`Keyring.created=True`),
  Smemo läuft weiter. Das Startlog enthält eine `ERROR`-Zeile mit Beispielpfad,
  sobald versiegelte Dateien gefunden werden.
* **Dateien** (Audio, Embeddings, Profile) sind ohne den alten Key verloren –
  Wiedergabe liefert `409`, die Pipeline setzt betroffene Sessions auf `failed`
  mit Hinweis auf `data/keys/master.key`.
* **DB-Felder** (Titel, Transkripte, Analysen, Labels) bleiben lesbar, weil sie
  noch im Klartext liegen (Stufe 3).
* **Logins** bleiben gültig (Argon2, unabhängig vom Master-Key). Die verpackten
  Benutzer-DEKs sind nicht mehr entpackbar und werden per
  `python scripts/repair_keys.py` neu ausgestellt (bisher ungenutzt → kein
  Datenverlust). Das Script berichtet außerdem, wie viele Dateien noch lesbar
  sind (`--no-file-check` überspringt die Leseprobe).

## 2c. Benutzer & Datenisolation

* `sessions.user_id` und `voice_profiles.user_id` ordnen Daten einem Konto zu.
* Jeder sessionbezogene Endpunkt prüft den Besitz serverseitig
  (`deps.can_access_session`); fremde Sessions liefern `404` (keine Existenz-Leaks).
* `GET /api/sessions` filtert nach `user_id`; nur Admins sehen alles.
* Voice-Profile werden dem Besitzer zugeordnet und beim Profilabgleich der
  Pipeline nur für dessen Sessions verwendet.
* Benutzerverwaltung nur für Admins (`/api/users`); der letzte Admin kann weder
  degradiert noch gelöscht werden.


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
* Schlüssel: `data/keys/master.key` (oder Docker-Secret) – **getrennt** von `data/`
  sichern, sonst sind verschlüsselte Daten später nicht mehr lesbar.
* Keine Audio- oder Transkriptdaten verlassen den Rechner.
* Löschen einer Session entfernt Audio, Transkript, Cluster und Analysen.
* Modelle liegen in `models/` (Bind-Mount, auf dem Host sichtbar): `sherpa/` für
  Diarization/Embeddings, `whisper/` für den faster-whisper-Cache.

## 8. Bewusste Grenzen (Prototyp)

* **Verschlüsselung erst Stufe 1:** Benutzer-Schlüssel (DEK) sind verpackt, aber
  Audio-Dateien, Transkripte und Analysen liegen noch im Klartext (Stufe 2/3 folgt).
  Bis dahin Festplattenverschlüsselung (BitLocker/FileVault/LUKS) voraussetzen.
* Ein Benutzer pro Konto; Rollen `admin`/`user`. Feingranulare Rechte (z. B.
  Freigaben zwischen Benutzern, TOTP/WebAuthn) folgen.
* SQLite ohne Mehrbenutzer-Transaktionen; ein Worker-Prozess. Weitere DBs
  (PostgreSQL/MariaDB/MSSQL) sind vorbereitet, aber noch nicht verdrahtet.
* Live-Vorschau-Segmente sind ungenauer als die finale Transkription.
