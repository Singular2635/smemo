# Smemo für iOS und Android

Gemeinsame native App-Basis mit React Native, Expo SDK 58, TypeScript und Expo Router.
Die App verbindet sich direkt mit der vorhandenen FastAPI-Schnittstelle. Transkription,
Sprechererkennung und KI-Auswertung laufen auf dem Smemo-Rechner, nicht auf dem Telefon.

## Enthalten

- Server-Adresse eingeben und den API-Token an einem geschützten Endpunkt prüfen.
- Verbindung im iOS-Schlüsselbund bzw. Android SecureStore speichern.
- Meetings auflisten, Transkripte mit Sprecherlabels lesen und Verarbeitungsstatus verfolgen.
- Mikrofonaufnahme als M4A, Datei-Import und Multipart-Upload an `/api/sessions`.
- Gestoppte Aufnahme/Import als lokalen Entwurf behalten; fehlgeschlagenen Upload erneut versuchen.
- Sprache automatisch erkennen oder Deutsch, Schweizerdeutsch bzw. Englisch vorgeben.
- Vorhandene KI-Vorlagen aus dem Backend laden und Auswertungen starten/anzeigen.
- Fehlgeschlagene Transkriptionen erneut verarbeiten.
- Native Tab-Navigation für Gespräche und Server-Verbindung; Aufnahme als eigener Dialog.
- Gesprächssuche, Statusfilter und Suche nach Text oder Sprecher im Transkript.
- Mikrofonpegel aus der tatsächlichen Aufnahme und lokale Audiovorschau mit Wiedergabe und Positionsregler.
- Lesbare Auswertungen, native Vorlagenauswahl und Teilen über den Systemdialog.
- Systemabhängiger Hell-/Dunkelmodus, skalierbare Schrift und reduzierte Animationen bei entsprechender Geräteeinstellung.

Dies ist eine erste Entwicklungsbasis. Die Bundles und native Konfiguration wurden geprüft;
die Android-App wurde im lokalen Emulator mit dem Backend verbunden und nach einem
Neustart erneut mit gespeichertem Login gestartet. Mikrofonaufnahme, M4A-Upload und
Transkription wurden im Emulator mit einer bekannten Sprachprobe vollständig geprüft.
Tests auf echten iOS-/Android-Geräten
stehen aus. Store-Veröffentlichung, Signierung für die Veröffentlichung,
Hintergrundaufnahme, Systemaudio, Live-PCM-Streaming, Offline-Transkription und
Dokument-Exporte sind noch nicht Teil der mobilen App. Die bestehende Weboberfläche
bietet weiterhin die übrigen Backend-Funktionen.

Aufnahme erfolgt im Vordergrund. Beim Wechsel in den Hintergrund wird gestoppt und
der Entwurf gespeichert. Audio liegt in Documents statt im löschbaren Cache.
Nach erfolgreichem Upload bleibt die lokale Audio-Datei zunächst erhalten; Speicherverwaltung
und automatische Bereinigung sind für eine spätere Version vorgesehen.

## Entwickeln

Auf dem eingerichteten Fedora-Rechner startet `../scripts/android-emulator.sh`
das virtuelle Android-Gerät samt Smemo-App. Mit `--build` wird der native
Development-Build neu erstellt. Details stehen im [Linux-Setup](../docs/LINUX.md).

Voraussetzung: Node.js 22.13+ aus einer unterstützten LTS-Linie, npm, für lokale native
Builds zusätzlich Android Studio/SDK bzw. macOS mit Xcode für iOS.

```bash
cd app
npm ci
npm start
```

Für einen eigenen lokalen Development-Build:

```bash
SMEMO_DEV_HTTP=1 npx expo run:android
# Auf einem Mac:
SMEMO_DEV_HTTP=1 npx expo run:ios
```

Die nativen Ordner werden durch Expo erzeugt und nicht von Hand gepflegt.
Nach einem Prebuild ohne `SMEMO_DEV_HTTP=1` muss die native Konfiguration für lokale
HTTP-Tests mit dieser Variable erneut generiert werden.
`npm run android`/`npm run ios` erstellen bzw. starten einen nativen Build;
sie benötigen die passende SDK-Installation. Für Tests in Expo Go den Dev-Server
mit `npm start` starten.
Die Web-Vorschau (`npm run web`) dient der UI-Entwicklung. Aufnahme/Import und
persistente Credentials sind nativ; nutze am Rechner für den regulären Betrieb die
Smemo-Weboberfläche auf Port 8080. Die API öffnet bewusst keine zusätzlichen CORS-Ursprünge.

## Verbindung zum installierten Backend

Das Fedora-Setup ist zunächst auf `127.0.0.1:8080` beschränkt und tokenpflichtig.
Der API-Token gehört **nicht** in `EXPO_PUBLIC_*`, JavaScript, EAS-Konfiguration oder Git.
Den Token anzeigen und in der App eingeben:

```bash
# Im Projektstamm
./scripts/podman.sh token
```

Die App verwendet den gemeinsamen API-Token. Im Mehrbenutzer-Betrieb entspricht
dies dem vom Backend vorgesehenen Administrator-Zugang per Token. Eine Anmeldung
mit Benutzername und Passwort ist in dieser App-Version noch nicht enthalten.

| Umgebung | Server-Adresse |
| --- | --- |
| iOS-Simulator auf demselben Mac wie das Backend | `http://127.0.0.1:8080` |
| Android-Emulator auf dem Backend-Rechner | `http://10.0.2.2:8080` |
| Android per USB mit Portweiterleitung | `http://127.0.0.1:8080` |
| Echtes iPhone/Android im Netz | Erreichbare HTTPS-Adresse oder ausdrücklich freigegebene LAN-Adresse |

Für Android mit USB-Debugging:

```bash
adb reverse tcp:8080 tcp:8080
adb reverse tcp:8081 tcp:8081
```

Für ein echtes Telefon über WLAN siehe [Linux-Setup](../docs/LINUX.md).
`localhost` auf dem Telefon verweist auf das Telefon. Ein iOS-Simulator auf einem
anderen Mac erreicht dieses Fedora-Backend ebenfalls nur über eine Netzverbindung.

Eine öffentliche Standard-URL kann in `.env.local` gesetzt werden:

```dotenv
EXPO_PUBLIC_API_URL=https://dein-smemo-server.example
```

Die App kann die URL jederzeit überschreiben. HTTP ist in eigenen Builds nur mit
`SMEMO_DEV_HTTP=1` aktiviert. Die EAS-Profile `development` und `preview` setzen dies
für das vertrauenswürdige lokale Testnetz. `production` aktiviert keine HTTP-Ausnahme.
Für Produktion HTTPS verwenden und Paket-/Bundle-ID vor Veröffentlichung prüfen.

## Prüfungen und Builds

Das Redesign wurde im lokalen Android-Development-Build mit echten Backend-Daten
geprüft: Suche und leere Ergebnisse, Statusfilter, Transkriptsuche, native
Vorlagenauswahl, System-Teilen, fehlerhafte und erfolgreiche Verbindungsprüfung,
eine kurze lokale Aufnahme, Audiovorschau, Wiederherstellung und Verwerfen des
Entwurfs sowie Sprachwechsel. Hell-/Dunkelwechsel und 160 % Systemschrift wurden
im Emulator geprüft. Native iOS-Gerätetests und eine Leistungsprüfung auf echten
Geräten stehen weiterhin aus.

```bash
npm run check
npm test
npx expo-doctor
npx expo export --platform ios --platform android
```

`@expo/fingerprint` verwendet gezielt `minimatch` 11.0.10 oder neuer per npm-Override,
damit dessen verwundbare transitive 10.x-Version nicht installiert wird.

Cloud-Builds sind optional und benötigen einen eigenen Expo-Account; iOS-Signierung
benötigt passende Apple-Zugangsdaten. Es wurde kein Account verknüpft und kein Upload
oder Store-Release ausgeführt.

```bash
npx eas-cli@latest build --profile development --platform android
npx eas-cli@latest build --profile preview --platform android
npx eas-cli@latest build --profile production --platform ios
```

## Struktur

```text
src/app/(tabs)/        Native Tabs mit Gesprächsliste und Verbindung
src/app/record.tsx     Aufnahme, Import, persistenter Entwurf und Vorschau
src/app/session/       Auswertungen, Transkript und Suche
src/app/analysis/      Native Vorlage-Auswahl als Form Sheet
src/components/        Gemeinsame UI-Bausteine, Symbole und Audio-Vorschau
src/theme/             Semantische Farben, Marke, Typografie, Abstände und Bewegung
src/lib/api.ts         Authentifizierter API-Client mit Zeitlimits und Fehlermeldungen
src/lib/connection.tsx Verbindung und sicherer Credential-Speicher
src/lib/types.ts       Datentypen und Statusanzeige passend zum Backend
tests/                 API-Vertragstests gegen einen lokalen HTTP-Testserver
app.config.ts          Berechtigungen, Bundle-IDs und HTTP-Entwicklungsoption
eas.json               Vorbereitete Build-Profile
```

Datei-Uploads verwenden `expo-file-system.File` als Multipart-Inhalt. Expo SDK 58
nutzt auch global `expo/fetch`; die älteren React-Native-Objekte mit ausschliesslich
`uri`, `name` und `type` können dort nicht als Datei hochgeladen werden.

Referenzen: [Expo SDK 58](https://docs.expo.dev/versions/v58.0.0/),
[Audio-Aufnahme](https://docs.expo.dev/versions/v58.0.0/sdk/audio/),
[SecureStore](https://docs.expo.dev/versions/v58.0.0/sdk/securestore/).
