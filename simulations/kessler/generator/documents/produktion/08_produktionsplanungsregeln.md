+++
id = "prod-08"
title = "Regeln für die Produktionsplanung"
format = "pdf"
version = "2.0"
date = "2025-04-07"
owner = "Produktionsplanung"
status = "geändert"
superseded_by = "prod-11"
+++
# Regeln für die Produktionsplanung

Verantwortlich: Produktionsplanung ({{people.jhuber.name}}), in Abstimmung mit der Leitung Produktion ({{people.produktionsleiter.name}}).

## 1. Prioritäten

1. Kundenaufträge mit bestätigtem Liefertermin (Drehteile und Lagerartikel ohne Bestand)
2. Lageraufträge für Artikel unter Mindestbestand
3. Lageraufträge zur Auffüllung auf Zielbestand

## 2. Frozen Zone

Der Plan der nächsten {{f.plan.frozen_alt}} ist eingefroren ("Frozen Zone"). Änderungen innerhalb dieser Zone nur mit Zustimmung der Leitung Produktion, zum Beispiel bei Maschinenausfall oder Eilaufträgen mit Freigabe der Geschäftsführung.

## 3. Losgrößen

- Kaltumformung: Mindestlosgröße {{f.plan.losgroesse}} je Artikel, damit sich das Rüsten lohnt. Kleinere Mengen nur für Kundenaufträge.
- Drehteile: Losgröße gleich Auftragsmenge plus 2 % Ausschusszuschlag.

## 4. Abstimmung

Täglich um {{f.plan.standup}} findet das Daily Standup von Produktionsplanung, Schichtleitungen und Lager statt (15 Minuten, am Planungsboard in Halle 1). Der Backlog (überfällige Aufträge) wird dort jeden Tag durchgesprochen. Terminverschiebungen meldet die Produktionsplanung sofort an den Vertriebsinnendienst.

## 5. Kapazität

Geplant wird mit 85 % der theoretischen Maschinenkapazität; der Rest ist Puffer für Rüsten, Störungen und Wartung (Wartungsplan beachten).
