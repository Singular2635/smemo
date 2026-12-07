# Smemo Client (nativ)

Nimmt **Mikrofon** und/oder **Systemaudio** (WASAPI-Loopback unter Windows,
PulseAudio-Monitor unter Linux) auf und streamt PCM-Chunks an die lokale Smemo-API.
Der Client läuft bewusst **nativ** (nicht in Docker), weil Container keinen Zugriff
auf die Audio-Geräte des Hosts haben.

## Installation

```powershell
python -m venv .venv-client
.\.venv-client\Scripts\python.exe -m pip install -e client
```

## Befehle

```powershell
# Geräte auflisten (inkl. Loopback-Geräte)
python -m smemo_client devices

# Backend-Erreichbarkeit prüfen
python -m smemo_client health --api http://127.0.0.1:8080

# Aufnahme: Mikro + System getrennt (empfohlen)
python -m smemo_client record --source split --title "Weekly" --live --speakers 3

# Nur Systemaudio / nur Mikro / beides gemischt
python -m smemo_client record --source system
python -m smemo_client record --source mic
python -m smemo_client record --source mixed

# Zeitlich begrenzt (z. B. 60 s), ohne Upload (nur lokale WAV-Datei)
python -m smemo_client record --source split --duration 60 --no-upload --out-dir .\recordings

# Datei-Upload (mit Sprecher-Vorgabe, 0 = automatisch)
python -m smemo_client upload C:\pfad\meeting.m4a --title "Kunde XY" --speakers 2

# Ohne Audio-Hardware testen: WAV-Datei "live" einspielen
python -m smemo_client record --simulate C:\pfad\test.wav --source mic --duration 6
```

## Aufnahme-Fenster (GUI)

```powershell
python -m smemo_client gui            # Fenster mit Quellenauswahl und Pegeln
python -m smemo_client gui --no-preview   # ohne automatische Pegel-Vorschau
```

Das Fenster (`smemo_client/gui.py`, Tkinter mit Sun-Valley-Design) verbindet sich
automatisch mit dem Backend (startet es bei Bedarf über `scripts/start.ps1`), listet Mikrofone,
Ausgänge und Anwendungen und bietet:

* **Hinzufügen** von Mikrofonen, **Ausgängen** (Loopback) und **Programmen**
  (Prozess-Audio, nur Windows – erkennt z. B. Teams); mehrere Einträge je Gruppe
  werden gemischt, Mikrofon und System/Programm bleiben getrennte Spuren,
* **Pegelanzeige** je Quelle als runder Balken mit Spitzenhalter und dB-Wert
  (Vorhören im Leerlauf, live während der Aufnahme),
* **Start / Pause / Stopp** inklusive Titel, Sprache, Sprecherzahl und Live-Vorschau,
* helles/dunkles Design: `SMEMO_GUI_THEME=dark`.

Sprache: „automatisch erkennen“ (Standard), Deutsch, **Schweizerdeutsch (Mundart)**,
Englisch, Französisch, Italienisch, … `gsw` wird serverseitig auf Deutsch mit
Mundart-Prompt abgebildet; die erkannte Sprache samt Dialekt-Einschätzung steht
danach auf der Session-Seite.

Beim Doppelklick-Start übernimmt `scripts/gui.cmd`/`scripts/gui.ps1` im Projektordner die Einrichtung
(`.venv-client`, Backend, Token, optionales `proc-tap` für Programm-Audio).

### Programm-Audio (nur Windows)

```powershell
.\.venv-client\Scripts\python.exe -m pip install "client[apps]"   # proc-tap
```

`proc-tap` nutzt WASAPI-Process-Loopback (Windows 10 2004+, 48 kHz/Stereo wird auf
16 kHz/Mono gewandelt). Fehlt das Paket, blendet die GUI nur die Programm-Auswahl aus.

## Token

Der Token wird per `--token` oder Umgebungsvariable `SMEMO_TOKEN` übergeben:

```powershell
$env:SMEMO_TOKEN = "<dein Token>"
```

## Aufnahmequellen

| `--source` | Spuren | Sprecherlogik im Backend |
|---|---|---|
| `mic` | Mikrofon | eine Spur → „Ich“ |
| `system` | Systemaudio | Diarization aller Stimmen |
| `split` | Mikro **und** System getrennt | Mikro = „Ich“, System = Diarization |
| `mix` | Mikro + System gemischt | Diarization auf dem Mix |

`split` ist der Standard, weil die Sprecherzuordnung damit am stabilsten ist
(lokale Stimme ist eindeutig, Remote-Stimmen werden getrennt).

## Sprecherzahl vorgeben

Mit `--speakers N` (bzw. `scripts/record.ps1 -Speakers N`) sagst du dem Backend vorab, wie
viele Personen sprechen – **dich eingerechnet**. Das ist der stärkste Hebel für eine
stabile Sprechertrennung. `0`/weglassen = automatische Erkennung. Bei `--source split`
wird die Zahl für die System-Spur um eins reduziert (Mikrofon gilt als „Ich“).

## Chunk-Protokoll

* Format: `int16` little-endian, mono, 16 kHz
* Chunk-Größe: 5 s (`--chunk-seconds`), Upload per `POST /api/capture/sessions/{id}/chunks?track=&seq=`
* `seq` ist monoton; bei Konflikt (409) bricht der Client mit Fehlermeldung ab
  (kein stilles Verwerfen von Audio)
* Lokales Backup: jede Spur wird zusätzlich als `.pcm` und am Ende als `.wav` unter
  `--out-dir` gespeichert (Standard: `./recordings/<session>/`)
