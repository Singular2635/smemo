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
python -m smemo_client record --source split --title "Weekly" --live

# Nur Systemaudio / nur Mikro / beides gemischt
python -m smemo_client record --source system
python -m smemo_client record --source mic
python -m smemo_client record --source mix

# Zeitlich begrenzt (z. B. 60 s), ohne Upload (nur lokale WAV-Datei)
python -m smemo_client record --source split --duration 60 --no-upload --out-dir .\recordings

# Datei-Upload
python -m smemo_client upload C:\pfad\meeting.m4a --title "Kunde XY"

# Ohne Audio-Hardware testen: WAV-Datei "live" einspielen
python -m smemo_client record --simulate C:\pfad\test.wav --source mic --duration 6
```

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

## Chunk-Protokoll

* Format: `int16` little-endian, mono, 16 kHz
* Chunk-Größe: 5 s (`--chunk-seconds`), Upload per `POST /api/capture/sessions/{id}/chunks?track=&seq=`
* `seq` ist monoton; bei Konflikt (409) bricht der Client mit Fehlermeldung ab
  (kein stilles Verwerfen von Audio)
* Lokales Backup: jede Spur wird zusätzlich als `.pcm` und am Ende als `.wav` unter
  `--out-dir` gespeichert (Standard: `./recordings/<session>/`)
