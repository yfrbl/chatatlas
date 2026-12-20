<div align="center">

<img src="images/chatatlas.svg" width="72" height="72" alt="">

# ChatAtlas

**The backup solution for ChatGPT**

[English](../README.md) · [Datenschutz](../SECURITY.md) · [Mitwirken](../CONTRIBUTING.md)

</div>

## Warum ChatAtlas?

Wie bist du damals zu dieser Entscheidung gekommen? Oft steckt die Begründung in einem alten Chat. Mit ChatAtlas kannst du sie auch dann nachlesen, wenn du dich bei ChatGPT nicht mehr anmelden kannst.

- **Du bestimmst, wo deine Kopie liegt.** Du importierst deine Exporte lokal und brauchst dafür keinen weiteren Cloud-Dienst.
- **Ein Stichwort reicht für die Suche.** Durchsuche mehrere Exporte auf einmal, auch wenn du den Chat-Titel oder das Datum vergessen hast.
- **Frühere Antworten bleiben greifbar.** Hat sich ein Chat geändert, kannst du die ältere Fassung öffnen. Fehlt er im nächsten Export, bleibt die gespeicherte Kopie erhalten.
- **Du kannst dein Wissen mitnehmen.** Öffne die Markdown-Dateien in deinem Lieblingseditor und verwende Lösungswege oder Code in anderen Projekten weiter.

ChatAtlas übernimmt nur die Inhalte deiner Importe. Exportiere regelmäßig, solange du Zugriff hast, und sichere dein Archiv separat.

![Lokale Demo mit fiktivem Chat über Astrofotografie](images/archive-light.png)

Mit `uv run --locked chatatlas demo` im Projektordner kannst du zehn erfundene Chats ausprobieren. Die Demo läuft schreibgeschützt und verwendet keine privaten Exporte. Mit Ctrl+C beenden.

Der bisherige Befehl `chatgpt-archive` funktioniert weiterhin und verwendet dasselbe Archiv.
Python ab 3.11 mit SQLite FTS5, Git und uv. Installation aus dem Projektordner mit
`uv tool install .`. Alternativ jeden Befehl mit `uv run` starten.

## Sprache

ChatAtlas verwendet die bevorzugte Browsersprache. Auf der Importseite oder unten in der Seitenleiste kannst du zwischen **Deutsch** und **English** wechseln. Ein lokales Cookie speichert die Auswahl. Für englische Terminalausgaben verwende zum Beispiel `chatatlas --lang en verify`. Die Inhalte der Exporte bleiben im Original.

## Ansichten im Archiv

Unter **Übersicht** findest du die Aktivität nach Startdatum in UTC, Projekte, Modellverteilung und den Jahresfilter. Jede Unterhaltung zählt mit ihrem aktuell ausgewählten Hauptverlauf. Codex-Aufgaben ohne Startdatum erscheinen unter „Alle Jahre“. **Backup-Verlauf** zeigt pro Git-Stand die Größe der deduplizierten Dateiobjekte. Der Platzbedarf der Git-Historie und der Chattexte kommt hinzu.

**Codex** durchsucht Aufgaben, Prompts und Antworten in den gespeicherten Codex-Dateien. Die Suche im Chat oder in einer Aufgabe springt mit den Pfeilen von Nachricht zu Nachricht. Pro Seite erscheinen bis zu 60 Nachrichten. Unter **Details** stehen Zeitangaben, Kennungen und Modellinformationen, soweit vorhanden.

**Exportdateien** enthält Originaldateien und die einzeln gespeicherten Chat-Datensätze. JSON lässt sich als Baum, Tabelle oder Rohtext öffnen. Feldbeschreibungen stammen aus dem integrierten Glossar und, soweit lesbar, der eingebetteten Exportdokumentation. Rohdaten können sensible Angaben und Verweise auf gelöschte Inhalte enthalten. **Einstellungen** zeigt die exportierten Modellpräferenzen schreibgeschützt.

Am rechten Rand der Seitenleiste lässt sich die Breite mit der Maus oder mit den Pfeiltasten ändern. Doppelklick oder Pos1 stellt die Standardbreite wieder her.

## Docker und Umbrel

**ChatAtlas 1.0.1 · Docker** Starte im Projektordner
`docker compose up --build -d` und öffne [ChatAtlas](http://127.0.0.1:8080/).
Die lokale Docker-Variante ist für einen vertrauenswürdigen Rechner gedacht.
Sie hat keine Anmeldung. Auf dem Server teilen alle Berechtigten ein Archiv.
[Serverbetrieb und Wiederherstellung](server.de.md) · [Umbrel-Paketentwurf](../packaging/umbrel/README.md)

Entwickelt von **Yannic Fraebel**. Der [Lizenzentwurf](../LICENSE) sieht
private und betriebsinterne Nutzung vor. Die rechtliche Freigabe und
Einreichung bei Umbrel stehen noch aus.

## Import im Browser

| Erstes Backup | Prüfung vor dem Import |
| --- | --- |
| ![Einstieg mit oder ohne vorhandenes Backup](images/welcome-de.png) | ![Zwei ZIP-Teile mit geprüfter Nummerierung](images/select-de.png) |

Öffne den von `chatatlas serve` ausgegebenen Link. Beim ersten Import zeigt
ChatAtlas, wie du deinen ChatGPT-Export anforderst. Mit **Ich habe bereits ein Backup**
gelangst du direkt zur Auswahl. Bei Folgeimporten öffnet **Backup importieren**
die Schnellauswahl. Über **Anleitung** kannst du den Assistenten erneut aufrufen.

Wähle alle ZIP-Teile eines Exports gemeinsam aus oder ziehe sie ins Fenster.
Für entpackte Exporte unter macOS liest **Ordner auswählen** direkt vom
Dateisystem. Wähle ausschließlich den Exportordner, da auch seine Unterordner
einbezogen werden. Einzelne Chat-JSON-Dateien enthalten keine Mediendateien.

Vor dem Import prüft ChatAtlas lokal Dateinamen, Größen und erkennbare Lücken
in der Nummerierung. Der native Ordnerdialog liefert dafür eine Zusammenfassung
und einen temporären Schlüssel. Bei normalen ZIPs liest der Browser das
Inhaltsverzeichnis. Bei ZIP64 und großen Verzeichnissen kann die Prüfung erst
beim Import erfolgen. Eine lückenlose Nummerierung garantiert keine Vollständigkeit.

Erst **Import starten** verarbeitet die Inhalte. Bei Drag & Drop und der
Dateiauswahl überträgt der Browser die Dateien dafür an den lokalen Server.
Die Anzeige zählt eingelesene Dateien und gefundene Chats. Anschließend werden
geänderte und neue Chats für die Suche aufbereitet.
Die Zeitprognose bezieht sich jeweils auf den laufenden Schritt. Für Schritte
ohne messbare Gesamtmenge wie den Git-Commit erscheint die verstrichene Zeit.

## Erster Import

```sh
chatatlas inspect "/Pfad/zum/Export.zip"
chatatlas import "/Pfad/zum/Export.zip"
chatatlas verify
chatatlas serve
```

Den ausgegebenen lokalen Link im Browser öffnen. Mit Ctrl+C beenden, bevor du
den nächsten Befehl startest. Der Viewer bindet nur an 127.0.0.1 und sperrt
externe Bilder. Markdown außerhalb des Viewers kann externe Inhalte enthalten.

- `inspect` und `import --dry-run` erstellen die Vorschau in einem temporären
  Ordner. Dafür ausreichend freien Speicher für entpackte Daten einplanen.
  Die Zahlen beziehen sich auf das resultierende Gesamtarchiv.
- Auch entpackte Ordner, einzelne conversations.json und mehrere eigenständige
  ZIPs eines Exports werden akzeptiert. Alle Teile gemeinsam angeben.
  Erkannt werden conversations.json sowie nummerierte Varianten mit - oder _.
- Standardziel ist `~/Documents/ChatGPT-Archiv`. Für ein anderes Ziel bei jedem
  Aufruf `--archive "/Pfad/zum/Archiv"` **vor** dem Unterbefehl angeben.
  Je Konto ein eigenes leeres Ziel verwenden. Quelle und Ziel getrennt halten.
- Für Folgeexporte denselben Importbefehl mit dem neuen Pfad verwenden. Die
  zuletzt importierte Fassung einer Chat-ID wird aktuell, auch bei einem älteren
  Export. Fehlende Chats bleiben bestehen. Geänderte Fassungen sind in Git
  verfügbar. Widersprüchliche IDs innerhalb eines Imports führen zum Abbruch.
- `chatatlas search "Suchbegriff"` durchsucht auch Alternativen per
  Phrasensuche. `stats` meldet Dateitypen und fehlende Referenzen.
- Nach abgebrochenen Schreibvorgängen zuerst den Git-Status im Ziel prüfen.
  Der Import überschreibt keine uncommitteten Änderungen an versionierten Dateien.

## Ablage und Grenzen

README.md gruppiert Chats nach Projekt und Archivstatus. Stabile Chatordner
unter chats/ enthalten conversation.md, normalisiertes conversation.json mit
dem gesamten Nachrichtenbaum, metadata.json und ggf. branches/. Die Markdown-
Ansicht folgt current_node, ersatzweise dem neuesten Blatt. Versteckte Inhalte
und Systemnachrichten bleiben im JSON. Projektfelder, projects.json und
gizmo_id dienen als Hinweise. Eine GPT-ID kann auch einen eigenen GPT bezeichnen.
Ohne Angaben bleibt die frühere Zuordnung erhalten oder es erscheint „Ohne Projekt“.

manifest.json ordnet Exportpfade und Chat-IDs zu. Andere Dateien einschließlich
zusätzlicher JSON-Daten landen unverändert unter objects/ mit SHA-256 als Namen.
Die Bibliothek zeigt sie auch ohne Chatverweis. Dateiendungen ergeben sich aus
gängigen Signaturen oder dem überlieferten Namen. Unbekannte DAT-Dateien können
.dat bleiben. Mehrdeutige Zuordnungen werden als fehlend behandelt. Der Bericht
erfasst nur erkannte Referenzen. Kein vollständiger Nachbau des ZIP-Containers,
kein Rückimport in ChatGPT. Originalexport bis zur eigenen Prüfung aufbewahren.

## Sicherung

Das Datenarchiv ist ein eigenes lokales Git-Repo ohne Remote. Es enthält
Klartext, auch frühere Versionen. Bei Bedarf einen verschlüsselten Speicherort
außerhalb synchronisierter Ordner wählen. **Immer den ganzen Archivordner
inklusive .git und objects/ sichern.** Git allein enthält weder Binärdateien
noch search.sqlite. `verify` prüft Git, SQLite und SHA-256 auch für frühere
Dateiobjekte. Fehlende Quellverweise werden separat gemeldet.

Optional führt `chatatlas backup` nach der Prüfung `restic backup` für
den gesamten Ordner aus. Erfordert separat installiertes Restic und ein bereits
initialisiertes, selbst gewähltes Ziel über RESTIC_REPOSITORY und z. B.
RESTIC_PASSWORD_FILE. Es gibt keinen automatischen Upload.

## Entwicklung

`uv run python -m unittest` erzeugt synthetische Exporte in einem temporären
Verzeichnis. Private Exporte und Datenarchive außerhalb des Quellrepos halten.

## Projekte und Chatansicht

Die Seitenleiste zeigt die sechs zuletzt aktualisierten Projekte. Unter
**Weitere Projekte** findest du alle übrigen. Ein Klick auf einen Ordner
öffnet die zugehörigen Chats. Der Projektname im Gespräch führt zurück zur
Liste. Mit ⌘K oder Strg+K öffnet sich die globale Suche. Über **Verlauf**
wechselst du zwischen verfügbaren Antwortzweigen und Git-Ständen.

**Projektnamen auf Umbrel**. Öffne auf dem Mac im lokalen ChatAtlas unter
**Projekte → Projektnamen** die Aktion **Namen herunterladen**. Die JSON-Datei
enthält ausschließlich Projekt-IDs und Namen. Bewahre sie privat auf.
Öffne auf Umbrel dieselbe Ansicht und wähle **Namensdatei öffnen**.
Nur leere Felder mit passender ID werden vorausgefüllt. Ergänze weitere
Namen anhand der letzten Chattitel und wähle **Namen speichern**.
Gespeicherte Namen bleiben bei Folgeimporten erhalten. Über **Benannte Projekte**
kannst du sie ändern. Bei älteren Archiven liest der nächste Import auch
Projekt-IDs aus `conversation_template_id` mit dem Präfix `g-p-`.

Mit `CHATGPT_ARCHIVE_APP_SYNC=0 chatatlas serve` kannst du den lokalen Abgleich deaktivieren. Standardmäßig liest das Tool die lokale ChatGPT-Seitenleiste und den
Chatkatalog aus `$CODEX_HOME` (standardmäßig `~/.codex`). Verwendet werden
`.codex-global-state.sqlite` und `sqlite/codex.db` im Lesemodus. Der Abgleich
erfolgt vor der Markdown-Erstellung. Es gibt keine Hintergrundabfrage und
keine Netzwerkanfrage. Auch die Vorschau berechnet die Zuordnungen.

Ein Konto muss über passende Projekt- oder Chat-IDs eindeutig erkennbar sein.
Explizite Projekt-IDs des Exports haben Vorrang. Eindeutige lokale Treffer
ergänzen oder korrigieren gespeicherte Zuordnungen. Ohne Treffer bleiben alte
Daten erhalten. Das gilt auch bei fehlender App-Datenbank oder geändertem Schema.
Der App-Cache kann unvollständig oder veraltet sein. Das Ergebnis im Browser
und in der CLI nennt die lokal zugeordneten Chats. Ein Chat ohne Projektangabe
im Cache wird nicht automatisch aus einem früheren Projekt entfernt.

Ergänzende Zuordnungen lassen sich mit
`chatatlas projects /Pfad/zu/projekte.json` bei gestopptem Viewer
lokal einspielen. Das Format ist ein Objekt mit Projekt-IDs als Schlüsseln.

```json
{"g-p-beispiel":{"name":"Beispiel","ids":["chat-id-1","chat-id-2"]}}
```

Der Befehl aktualisiert das Manifest, die Übersicht und die Metadaten der
zugeordneten Gespräche im privaten Git-Archiv. Fehlende Chats werden dadurch
nicht angelegt. Bereits zugeordnete IDs bleiben bei späteren Exporten ohne
Projektfelder erhalten. Eine manuelle Ergänzung ist nur nötig, wenn weder Export noch lokaler
App-Cache die Zuordnung liefern. Keine privaten Listen im Quellrepo ablegen.

## Folgeimporte und Importbericht

Nach jedem erfolgreichen Import zeigt **Importbericht** die neuen, geänderten
und im letzten Export fehlenden Chats und Dateien mit Links an. Die CLI gibt
die Anzahlen aus. Chatänderungen beziehen sich auf das normalisierte
Gesprächs-JSON. Die App-Projektzuordnung wird separat gemeldet. Dateien
werden nach Exportpfad und Inhalt verglichen, Gesprächsdateien zählen als
Chats. Ein Teilimport ist ebenfalls eine Vergleichsbasis. Der Bericht über
fehlende Einträge bedeutet daher keine Löschung. Beim ersten Lauf nach einem
Upgrade wird der bisherige Archivbestand als Vergleich verwendet.

Die lokale Datei `.git/chatgpt-import.json` enthält den letzten Bericht und
den Dateicache. Unveränderte Quellen lassen sich an Dateisystemmerkmalen
wiedererkennen. Bei einem neuen ZIP werden die Inhalte geprüft, vorhandene
Objekte per SHA-256 wiederverwendet und nur betroffene Chats neu gerendert
und indexiert. Die Vorschau verändert den gespeicherten Stand nicht.

## Medien und Formatierung

Die Bibliothek bündelt identische Inhalte. Suche und Filter umfassen Bilder,
PDFs, Audio und Video sowie Dokumente. Export-Metadaten liegen unter **Intern**.
**Generiert** nutzt Hinweise aus Assistentennachrichten, Herkunftsangaben und
Dateinamen. Die Erkennung ist eine Annäherung. Vorschauen hängen von der
Formatunterstützung des Browsers ab. Die Zuordnungstabelle des Exports wird
auch bei bereits importierten Archiven zur Anzeige der Originalnamen genutzt.

Die Gesprächsansicht rendert das gespeicherte JSON lokal mit Markdown,
Syntaxfarben und MathML. Externe Quellen werden nur beim Anklicken geöffnet.
Nicht alle interaktiven ChatGPT-Elemente und Quellen sind im Export enthalten.

## Technik

Flask stellt das Archiv lokal bereit. Jinja rendert die Chatansicht und HTMX aktualisiert Navigation und Suchvorschläge. Skripte, Stylesheets und Übersetzungen liegen im Python-Paket. Die Anwendung benötigt weder ein CDN noch Node.js. Bestehende Archive lassen sich direkt öffnen.

## Chats und Medien löschen

Unter **Einstellungen → Alle Chats und Medien löschen** bestätigst du mit
`DELETE`. Das leert das gesamte Archiv einschließlich Projekten, Exportdateien
und Suchindex. Auf dem Server verlieren alle Nutzer auch die bisherige
Git-Historie. Auf dem Desktop bleiben frühere Git-Versionen erhalten.
Die Löschliste verhindert einen erneuten Import gelöschter Chats und Medien.
Separate Sicherungen und ursprüngliche Exporte bleiben unberührt.

Öffne den Chat und klicke oben auf den Papierkorb. Für eine Datei wähle
**Bibliothek → Löschen**. Prüfe den Namen und bestätige mit **Dauerhaft löschen**.

Ein gelöschter Chat verschwindet mit allen Zweigen aus dem aktiven Archiv und
der Suche. Seine Medien bleiben separat erhalten. Das Löschen einer Datei
entfernt sie und ihre Verknüpfungen in allen Chats. Bei Folgeimporten sperrt
das Archiv die Chat-ID bzw. die bekannten Datei-IDs und den SHA-256-Hash.
Identische Kopien bleiben auch nach Umbenennung gesperrt. Geänderte Dateien
mit neuer ID gelten als neu.

Die Sperrliste gehört zum jeweiligen Archiv. Frühere Git-Stände, separate
Sicherungen, Originalexport und ChatGPT selbst bleiben unverändert. Rohdaten
können weiterhin Dateinamen enthalten. Dies ist keine sichere Datenvernichtung.
