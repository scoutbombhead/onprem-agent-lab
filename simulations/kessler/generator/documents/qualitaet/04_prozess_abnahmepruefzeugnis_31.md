+++
id = "qual-04"
title = "Prozess Abnahmeprüfzeugnis 3.1"
format = "pdf"
version = "2.0"
date = "2025-03-03"
owner = "Qualitätsmanagement"
status = "gültig"
+++
# Prozess Abnahmeprüfzeugnis 3.1

Viele Kunden aus dem Maschinenbau verlangen für sicherheitsrelevante Verbindungen ein Abnahmeprüfzeugnis 3.1 nach EN 10204. Das Zeugnis bestätigt, dass die gelieferte Charge geprüft wurde, und nennt die Prüfergebnisse. Es wird von der Qualitätsabteilung ausgestellt, die von der Fertigung unabhängig ist.

## 1. Anforderung

- Der Kunde fordert das Zeugnis {{f.zeugnis.anforderung}} an; der Vertriebsinnendienst vermerkt es im Auftrag.
- Zeugnisse mit der Bestellung sind kostenlos. Wird ein Zeugnis nachträglich angefordert, berechnen wir eine Bearbeitungsgebühr von {{f.zeugnis.nachtraeglich}} je Zeugnis.
- Für Handelsware (Dübel) stellen wir keine 3.1-Zeugnisse aus, sondern leiten das Herstellerzeugnis weiter.

## 2. Inhalt des Zeugnisses

| Angabe | Quelle |
| --- | --- |
| Artikel, Charge, Menge, Auftragsnummer | ERP |
| Werkstoff und Schmelze | Werkszeugnis des Drahtlieferanten |
| Maß- und Gewindeprüfung | Prüfprotokoll Endprüfung |
| Härte (Stahl 8.8, 10.9, 12.9) | Prüfprotokoll Endprüfung |
| Werkstoffnachweis Edelstahl | RFA-Ergebnis aus dem Wareneingang |
| Schichtdicke (verzinkte Teile) | Prüfprotokoll Galvanik-Rücklieferung |

**Für Teile aus Edelstahl A2 oder A4** ersetzt der Werkstoffnachweis per Röntgenfluoreszenzanalyse (RFA) die Härteprüfung. Ohne RFA-Ergebnis zur Charge darf kein 3.1-Zeugnis für Edelstahlteile ausgestellt werden.

## 3. Ablauf

1. Vertriebsinnendienst markiert den Auftrag mit "3.1".
2. Qualitätsmanagement stellt nach der Kommissionierung die Daten der gelieferten Charge zusammen.
3. Das Zeugnis wird von einer Person der Qualitätsabteilung unterschrieben und innerhalb von {{f.zeugnis.frist}} nach Lieferung per E-Mail an den Kunden geschickt.
4. Zeugnisse werden {{f.zeugnis.aufbewahrung}} archiviert.
