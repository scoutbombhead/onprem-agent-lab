+++
id = "vert-03"
title = "Lieferbedingungen"
format = "pdf"
version = "2026.1"
date = "2026-01-01"
owner = "Lager und Versand"
status = "gültig"
+++
# Lieferbedingungen

Ergänzend zu unseren Allgemeinen Verkaufs- und Lieferbedingungen gilt für Lieferungen innerhalb Deutschlands:

## Lieferzeiten

| Art der Ware | Lieferzeit (Lead Time) |
| --- | --- |
| Lagerartikel | {{f.liefer.lieferzeit_lager}} ab Auftragseingang |
| Lagerartikel, derzeit ohne Bestand | laut Angabe in der Auftragsbestätigung |
| Drehteile nach Kundenzeichnung | laut Angebot, in der Regel 15 bis 20 Arbeitstage |

Aufträge über Lagerartikel, die bis **{{f.liefer.cutoff}}** eingehen, verlassen das Werk am nächsten Arbeitstag. Später eingehende Aufträge zählen als am Folgetag eingegangen.

## Versandkosten

| Warenwert netto | Versandkosten |
| --- | --- |
| ab {{f.agb.frei_haus_2026}} | frei Haus |
| unter {{f.agb.frei_haus_2026}} | Pauschale {{f.liefer.pauschale}} |
| Expresszustellung (nächster Tag bis 12 Uhr) | Aufschlag {{f.liefer.express}} |

Pakete bis {{f.liefer.paket_bis}} versenden wir per Paketdienst, schwerere Sendungen per Spedition auf Europalette. Paletten werden nicht berechnet und nicht zurückgenommen.

## Selbstabholung

Abholung im Werk {{company.city}} ist {{f.liefer.abholung}} möglich. Bitte die Abholung bis zum Vortag beim Vertriebsinnendienst anmelden.

## Lieferadressen

Wir liefern an die in der Bestellung genannte und bei uns hinterlegte Lieferadresse. Neue Lieferadressen legen wir erst nach schriftlicher Bestätigung durch den Kunden über die hinterlegten Kontaktdaten an.
