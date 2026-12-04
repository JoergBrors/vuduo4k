# Smart Bouquet Manager
Initialer Prototyp für OpenATV auf der VU+ Duo 4K. Python 3 ohne externe Bibliotheken.
## Start
`python3 app.py --directory /etc/enigma2` startet eine nur lokal gebundene Vorschau auf Port 8090. Vom Mac: `ssh -L 8090:127.0.0.1:8090 root@vuduo4k`, dann http://localhost:8090. Keine Änderungen am Receiver durch die Weboberfläche.
## Bedienung
Sender aus lamedb (Version 4) anzeigen, suchen, auswählen und als Bouquet herunterladen. Der Import erfolgt in dieser Version manuell; bestehende Bouquets werden nicht überschrieben.
## Build
`make test`, `make package` (Linux mit ar und tar). Das CI-Artefakt enthält IPK und SHA256SUMS. Kein automatisches Release. Paket installiert Dateien unter /opt/smartbouquetmanager; kein Autostart.
## Grenzen
ASTRA-Import, HD/UHD-/FTA-Klassifikation, KI, Schreibtransaktionen und IPK-Gerätetest stehen aus. Keine Ableitung von Empfangsberechtigung aus Sendernamen. Offizielle ASTRA-Daten erst nach Prüfung der Nutzungsbedingungen integrieren.
