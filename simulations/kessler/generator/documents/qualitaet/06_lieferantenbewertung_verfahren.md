+++
id = "qual-06"
title = "Verfahrensanweisung Lieferantenbewertung"
format = "pdf"
version = "2.1"
date = "2024-11-15"
owner = "Qualitätsmanagement"
status = "gültig"
+++
# Verfahrensanweisung Lieferantenbewertung

Alle Lieferanten von Produktionsmaterial, Handelsware und Oberflächenbehandlung werden einmal jährlich im Januar bewertet. Die Bewertung erstellen Einkauf und Qualitätsmanagement gemeinsam.

## 1. Kriterien und Gewichtung

| Kriterium | Gewichtung | Datenquelle |
| --- | --- | --- |
| Qualität (Reklamationen, ppm, Werkszeugnisse) | {{f.lieferanten.gewicht_qualitaet}} | Wareneingangsprüfung, Reklamationen |
| Liefertreue (Termin und Menge) | {{f.lieferanten.gewicht_liefertreue}} | ERP |
| Preis und Konditionen | {{f.lieferanten.gewicht_preis}} | Einkauf |

Jedes Kriterium wird mit 0 bis 100 Punkten bewertet; die Gesamtpunktzahl ist der gewichtete Durchschnitt.

## 2. Einstufung

| Klasse | Gesamtpunktzahl | Folge |
| --- | --- | --- |
| A | ab {{f.lieferanten.grenze_a}} | bevorzugter Lieferant |
| B | {{f.lieferanten.grenze_b}} bis unter {{f.lieferanten.grenze_a}} | Lieferant mit Verbesserungsbedarf; Gespräch mit dem Einkauf |
| C | unter {{f.lieferanten.grenze_b}} | Maßnahmenplan innerhalb von 3 Monaten, sonst Suche nach Ersatz |

## 3. Neue Lieferanten

Neue Lieferanten werden vor der ersten Bestellung mit einer Selbstauskunft und einem Erstmuster freigegeben. Für Oberflächenbehandlung ist zusätzlich ein Lieferantenaudit vor Ort Pflicht.
