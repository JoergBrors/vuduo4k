# ADR 0002 – ASTRA offline import
**Partly superseded by [ADR 0010](0010-astra-download.md):** an opt-in download exists now.

Quelle: https://astra.de/tv-radio-mehr/senderuebersicht?layout=list&pager=no
Die angezeigte Tabelle enthält Name, Sprache, Orb Pos., Verschlüsselungssystem, Qualität, Pol., SR, Frequenz und Paket / frei empfangbar. Das XLSX-Binärformat der tatsächlichen Exportdatei ist noch nicht praktisch verifiziert. Import nutzt erste Standard-XLSX-Tabelle, Header-Aliase, Größenlimit und keine Netzwerkanfragen. Herkunft nur aus explizitem Herkunftsfeld, nicht aus Empfangsland. Keine regelmäßigen Downloads bis Nutzungsrechte geklärt. Matching erfordert eindeutigen Namen plus Transponder; Abweichungen bleiben ungeklärt. Keine KI-generierten IDs. CLI schreibt nur stdout.

## Ergänzung 2026-12-04
Die Nutzungsbedingungen (https://astra.de/nutzungsbedingungen-1, Text der SES S.A.) erlauben Nutzung ausschließlich zu privaten Zwecken, untersagen Weiterverarbeitung/Verteilung und Deep-Linking; das Impressum untersagt kommerzielle Weitergabe. Zu automatisierten Abrufen findet sich keine Aussage. Entscheidung: kein Netzwerkabruf von astra.de, nur vom Benutzer gespeicherte Dateien, keine Quelldaten im Repository. Ob die lokale Auswertung zulässig ist, ist nicht rechtlich geprüft. Der Importer sucht die Kopfzeile in den ersten 30 Zeilen, liest das erste Blatt laut Workbook und wertet leere oder widersprüchliche Zugangsangaben als unbekannt.

## Ergänzung: echte Exportdatei geprüft (2026-12-04)
Der Button „XLSX Herunterladen“ erzeugt die Datei im Browser (SheetJS) aus `/channel-finder/listing` (JSON). Beobachtet: 1567 Zeilen über mehrere Satelliten, Position als `19.20`, Spalte „Provider“ enthält `tv`/`radio`/`hbb tv`. Das JSON enthält zusätzlich `countries` und `packages`. Beides wird als manuell gespeicherte Datei importiert. Die Schnittstelle ist nicht dokumentiert; Stabilität ist nicht zugesichert.
