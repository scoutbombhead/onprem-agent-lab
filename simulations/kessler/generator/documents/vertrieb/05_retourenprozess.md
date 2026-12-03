+++
id = "vert-05"
title = "Retourenprozess"
format = "pdf"
version = "1.2"
date = "2025-04-01"
owner = "Vertrieb"
status = "geändert"
superseded_by = "vert-06"
+++
# Retourenprozess

Dieser Prozess beschreibt, wie Rücksendungen von Kunden bearbeitet werden. Er gilt für mangelfreie Ware, die der Kunde zurückgeben möchte (zum Beispiel Fehlbestellung). Reklamationen wegen Mängeln laufen über das Reklamationsmanagement der Qualitätsabteilung.

## Voraussetzungen

- Rücksendungen sind nur innerhalb von **{{f.retoure.frist_alt}} nach Lieferung** möglich.
- Zurückgenommen werden nur Lagerartikel in ungeöffneter Originalverpackung.
- Drehteile nach Kundenzeichnung und Auslaufartikel sind von der Rücknahme ausgeschlossen.
- Der Warenwert der Rücksendung muss mindestens {{f.retoure.mindestwert}} netto betragen.

## Ablauf

1. Der Kunde meldet die Rücksendung beim Vertriebsinnendienst an (E-Mail oder Telefon).
2. Der Vertriebsinnendienst prüft die Voraussetzungen und vergibt eine Retourennummer (RMA).
3. Der Kunde schickt die Ware mit Retourennummer auf eigene Kosten zurück.
4. Der Wareneingang prüft Menge und Zustand und meldet das Ergebnis an den Vertriebsinnendienst.
5. Der Kunde erhält eine Gutschrift abzüglich einer Wiedereinlagerungsgebühr von {{f.retoure.gebuehr}}.

## Sonderfälle

Bei Fehllieferungen durch Kessler (falscher Artikel, falsche Menge) holen wir die Ware kostenlos ab; es fällt keine Gebühr an. Diese Fälle werden zusätzlich als interner Fehler erfasst.
