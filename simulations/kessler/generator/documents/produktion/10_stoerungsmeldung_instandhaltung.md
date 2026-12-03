+++
id = "prod-10"
title = "Störungsmeldung und Instandhaltung"
format = "pdf"
version = "1.0"
date = "2025-11-20"
owner = "Produktion"
status = "gültig"
+++
# Störungsmeldung und Instandhaltung

## 1. Störung melden

Jede Störung, die länger als 10 Minuten dauert, wird am Störmeldeterminal der Halle erfasst: Anlage, Beschreibung, Stillstand ja oder nein. Das Terminal informiert automatisch die Instandhaltung und die Schichtleitung.

## 2. Reaktionszeiten der Instandhaltung

| Priorität | Situation | Reaktionszeit |
| --- | --- | --- |
| 1 | Anlage steht, Kundenauftrag betroffen | {{f.stoerung.reaktion}} |
| 2 | Anlage steht, nur Lagerfertigung betroffen | 2 Stunden |
| 3 | Anlage läuft eingeschränkt | nächster Arbeitstag |

## 3. Nach der Reparatur

Die Instandhaltung dokumentiert Ursache, Ersatzteile und Dauer im Instandhaltungsmodul. Nach Arbeiten am Werkzeugraum oder an Sicherheitseinrichtungen gibt die Schichtleitung die Anlage frei; bei Pressen zusätzlich Erstteilprüfung wie nach einem Werkzeugwechsel.
