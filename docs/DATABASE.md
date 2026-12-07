# Datenbanken: aktueller Stand

## Aktiv: SQLite (Standard)

Smemo speichert alles in **einer Datei**: `data/smemo.sqlite3` (WAL-Modus). Das ist
für den Einzelplatz-Betrieb gedacht und ohne Installation nutzbar.

* Schema, Migrationen und alle Abfragen liegen in `backend/app/db.py` und
  `backend/app/repository.py` und sind **SQLite-spezifisch**
  (`?`-Platzhalter, `PRAGMA`, `AUTOINCREMENT`, `ON CONFLICT`).
* Der Setup-Assistent (`Launcher → Setup-Assistent → Datenbank`) prüft SQLite
  (Datei anlegen/Schreibrechte) und kann die Auswahl in der `.env` festhalten.

## Vorbereitet: PostgreSQL, MariaDB/MySQL, Microsoft SQL Server

Der Assistent kann diese Ziele bereits **konfigurieren und die Verbindung testen**:

| Engine | Standardport | Treiber (manuell installieren) |
|---|---|---|
| PostgreSQL | 5432 | `pip install "psycopg[binary]"` (oder `psycopg2`) |
| MariaDB/MySQL | 3306 | `pip install pymysql` |
| SQL Server | 1433 | `pip install pymssql` |

Gespeicherte Werte (nur in `.env`, **nie** in `config.json`):

```
SMEMO_DB_ENGINE=sqlite|postgresql|mariadb|mssql
SMEMO_DB_HOST=…
SMEMO_DB_PORT=…
SMEMO_DB_NAME=…
SMEMO_DB_USER=…
SMEMO_DB_PASSWORD=…      # nur hier, nie im Repo
```

## Assistent: Treiber installieren und Datenbank anlegen

Im Setup-Assistenten (Registerkarte **4 · Datenbank**) gibt es dafür zwei Knöpfe:

* **„Treiber installieren"** – führt `pip install` im gewählten Ziel aus:
  * **Dieses Python (Test/Anlegen)** *(Standard)*: dort laufen Verbindungstest und
    `CREATE DATABASE` des Assistenten – ohne Treiber hier bleibt der Test rot.
  * **Backend-Umgebung (.venv, Betrieb)**: für den lokalen Backend-Betrieb; die
    Prüfung läuft per Subprozess (`<venv-python> -c "import pymysql"`), weil
    `importlib.util.find_spec` nur den eigenen Prozess sieht.
  * Fehlt `pip` in der Umgebung, wird vorher `python -m ensurepip --upgrade` versucht.
  * Ohne Internet/Rechte erscheint der Befehl zum Kopieren im Launcher-Protokoll.
* **„Datenbank anlegen"** – SQLite: legt die Datei an. Server-Datenbanken:
  `CREATE DATABASE` über eine Verbindung **ohne** Ziel-Datenbank
  (PostgreSQL `dbname=postgres`, SQL Server `master`, MariaDB ohne `database`).
  * Der Name wird gegen `^[A-Za-z0-9_]{1,63}$` geprüft und dialektgerecht quotiert
    (Backticks / `"…"` / `[…]`) – keine Nutzereingabe ungefiltert in SQL.
  * MariaDB: `CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci`
    (Umlaute/Emoji in Transkripten), PostgreSQL: `ENCODING 'UTF8'`.
  * Nötig ist das Recht `CREATE` (PostgreSQL: `CREATEDB`; SQL Server: `dbcreator`).
    Fehlt es, zeigt der Assistent die Servermeldung an.

Für den **Container** muss der Treiber zusätzlich ins Image (der Assistent kann das
nicht): Zeile in `backend/requirements.txt` ergänzen und `docker compose build api`.

Manuell (falls der Assistent keine Rechte hat) – MariaDB:

```sql
CREATE DATABASE smemo CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'smemo'@'%' IDENTIFIED BY '…';
GRANT ALL PRIVILEGES ON smemo.* TO 'smemo'@'%';
FLUSH PRIVILEGES;
```

## Was noch fehlt (bewusst offen)

Das Backend nutzt **weiterhin SQLite**. Für einen echten Server-Betrieb sind nötig:

1. **Adapter-Schicht** in `backend/app/db.py`: Platzhalter (`?` → `%s`), Typen
   (`AUTOINCREMENT`/`SERIAL`/`IDENTITY`), `ON CONFLICT` je Dialekt.
2. **Schema + Migrationen** portabel machen (`db.py::SCHEMA`, `_migrate`).
3. **Nebenläufigkeit**: SQLite-WAL durch echte Transaktionen/Connection-Pooling
   ersetzen (`repository.py` ist derzeit synchron auf Thread-lokalen Verbindungen).
4. **Wartungs-/Migrationsskripte** (`scripts/seal_db.py`) dialektfähig machen.
5. **Tests**: eigene Testläufe je Engine (Docker-Services), damit die Suite nicht
   nur gegen SQLite grün ist.

Bis dahin ist die Auswahl im Assistenten eine **Vorbereitung**: Werte werden
gespeichert und getestet, das Backend bleibt bei SQLite. Der Assistent weist im
Dialog ausdrücklich darauf hin.
