# ChatAtlas auf dem Server

Der private Release Candidate ist noch nicht im Umbrel Store gelistet.
Starte im Projektordner `docker compose up --build -d` und öffne
[ChatAtlas](http://127.0.0.1:8080/). Stoppen mit `docker compose stop`.
Die lokale Variante hat keine Anmeldung. Gib den Port niemals im Netzwerk
frei. Alle mit Zugriff können sämtliche Chats lesen, importieren und löschen.
Auf Umbrel muss die Anmeldung über den App-Proxy aktiv bleiben. Für die
Übertragung im Netzwerk HTTPS verwenden.

Wähle alle ZIP-Teile gemeinsam aus. Die Daten werden auf den Server übertragen.
Lass den Tab bis zum Ende der Übertragung offen. Während der Verarbeitung
kannst du die Seite neu laden. Nach einem Übertragungsabbruch zuerst den
Importbericht prüfen, dann die Auswahl wiederholen. Auf dem Server gibt
es keinen lokalen App-Abgleich. Projektinformationen stammen aus dem Export
und bereits gespeicherten Zuordnungen.

Für große entpackte Exporte lässt sich optional genau ein vertrauenswürdiger
Ordner schreibgeschützt nach `/imports` einbinden und mit
`CHATATLAS_INBOX=1` freigeben. Dann „Serverordner verwenden“ wählen.
Keine privaten Stammverzeichnisse einbinden. Für Uploads gelten 16 GiB,
100.000 Einträge, 32 GiB entpackt und 512 MiB pro JSON-Datei. Bei Platzmangel
Speicher freigeben. Die Verarbeitung benötigt vorübergehend eine Archivkopie.

Vor Updates den Dienst stoppen und das gesamte Volume inklusive versteckter
Dateien verschlüsselt sichern. Das Archiv liegt in `/data/archive`. Git allein
enthält weder alle Medien noch den Suchindex. Das alte Volume erst nach
erfolgreicher Wiederherstellung und Prüfung einer Kopie aufgeben. Die
[Befehle für Sicherung und Wiederherstellung](server.md#backup-restore-and-upgrade)
gelten auch für die deutsche Oberfläche. Bei Startproblemen Benutzerrechte
(1000:1000), freien Speicher und laufende Instanzen prüfen.
