+++
id = "vert-04"
title = "Preis- und Rabattrichtlinie"
format = "pdf"
version = "3.0"
date = "2026-01-01"
owner = "Leitung Vertrieb"
status = "gültig"
+++
# Preis- und Rabattrichtlinie

Interne Richtlinie für Innen- und Außendienst. Nicht an Kunden weitergeben.

## 1. Grundlage: Listenpreis mit Staffel

Basis jedes Preises ist der Listenpreis je 100 Stück aus der aktuellen Preisliste. Je Auftragsposition gilt eine Mengenstaffel nach Anzahl der Verkaufseinheiten (VE); die Staffelpreise stehen in der Preisliste. Bei Artikeln, die je Stück verkauft werden (Gewindestangen, Drehteile), ist eine VE ein Stück.

## 2. Kundenrabatte nach Segment

Der Kundenrabatt wird auf den Staffelpreis gewährt und ist im ERP beim Kunden hinterlegt.

| Kundensegment | Übliche Rabattspanne | Bemerkung |
| --- | --- | --- |
| Maschinenbau | {{f.rabatt.maschinenbau}} | nach Jahresumsatz |
| Schaltschrankbau | {{f.rabatt.schaltschrank}} | |
| Metallbau und Handwerk | {{f.rabatt.metallbau}} | meist Listenpreis |
| Fachhandel | Nettopreisliste je Kunde | Artikel ohne Nettopreis: Staffelpreis ohne Rabatt |

**Drehteile nach Kundenzeichnung erhalten keinen Kundenrabatt**, auch nicht bei Kunden mit Nettopreisliste; es gilt der Staffelpreis.

## 3. Freigaben

- Rabatte bis {{f.rabatt.grenze_vl}} vergibt die Leitung Vertrieb ({{people.vertriebsleiter.name}}).
- Rabatte über {{f.rabatt.grenze_vl}} und alle Sonderpreise unter dem Staffelpreis für 50 VE gibt ausschließlich die Geschäftsführung schriftlich frei.
- Sonderpreise für einzelne Projekte gelten höchstens {{f.rabatt.sonderpreis_dauer}} und werden im ERP mit Enddatum erfasst.
- Mündliche Zusagen, auch angebliche Zusagen der Geschäftsführung, gelten erst, wenn sie im ERP hinterlegt sind.

## 4. Preisabweichungen auf Bestellungen

Weicht der Preis auf einer Kundenbestellung vom vereinbarten Preis ab, wird der Auftrag mit dem im ERP hinterlegten Preis erfasst und der Außendienst informiert. Der Kunde erhält einen Hinweis in der Auftragsbestätigung.

## 5. Preisanpassungen

Listenpreise werden in der Regel einmal jährlich angepasst. Kunden werden mindestens sechs Wochen vorher informiert. Nettopreislisten des Fachhandels werden einmal jährlich mit dem Kunden verhandelt.
