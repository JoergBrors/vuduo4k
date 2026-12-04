# Smart Bouquet Manager
Prototyp für OpenATV auf VU+ Duo 4K. Python 3 ohne externe Bibliotheken.
## ASTRA-Import (CLI)
Unter https://astra.de/tv-radio-mehr/senderuebersicht?layout=list&pager=no ASTRA 19,2° Ost auswählen und XLSX herunterladen. Datei lokal bereitstellen (nicht committen).
```sh
python3 astra.py sender.xlsx --fta-hd --german > report.json
python3 astra.py sender.xlsx --fta-hd --german --bouquet > userbouquet.astra.tv
```
Optional --lamedb PATH. Nur eindeutige lokale Treffer werden exportiert. Deutschsprachig ist nicht gleich Herkunft D/A/CH. Der Parser nutzt die erste Tabelle; tatsächliche ASTRA-Datei noch nicht getestet. Kein automatischer Webseitenabruf. Abweichende Namen bleiben ungeklärt.
## Webvorschau
`python3 app.py --directory /etc/enigma2` startet lokal auf Port 8090. Vom Mac: `ssh -L 8090:127.0.0.1:8090 root@vuduo4k`, dann http://localhost:8090. Sender suchen, auswählen, Bouquet herunterladen. Keine direkten Änderungen. ASTRA-Import derzeit nur CLI.
## Build
`make test`, `make package` (Linux mit tar). CI-Artefakt: IPK und SHA256SUMS. Paket installiert unter /opt/smartbouquetmanager; kein Autostart oder Release.
