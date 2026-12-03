+++
id = "bv-01"
title = "Betriebsvereinbarung über IT- und KI-Systeme"
format = "pdf"
version = "1.0"
date = "2025-10-15"
owner = "Personal"
status = "geändert"
superseded_by = "bv-02"
+++
# Betriebsvereinbarung über IT- und KI-Systeme

zwischen der {{company.name}}, vertreten durch den Geschäftsführer {{people.mkessler.name}}, und dem Betriebsrat, vertreten durch den Vorsitzenden {{people.pfischer.name}}.

## § 1 Gegenstand

Diese Vereinbarung regelt Einführung und Nutzung von IT-Systemen, die technisch geeignet sind, Verhalten oder Leistung von Beschäftigten zu überwachen, insbesondere den internen KI-Assistenten ("Kessler-Assistent") für Dokumentensuche und Auftragserfassung. Sie gilt für alle Beschäftigten am Standort {{company.city}}.

## § 2 Grundsätze

- Der KI-Assistent läuft ausschließlich auf Servern im Werk. Daten werden nicht an Dritte oder in eine Cloud übermittelt.
- Der Assistent schlägt vor, Menschen entscheiden. Jede Aktion im ERP (zum Beispiel ein Auftragsentwurf) muss von einer berechtigten Person freigegeben werden.
- Der Assistent beantwortet Fragen nur aus Dokumenten, die die fragende Person ohnehin öffnen darf.
- Eine Leistungs- oder Verhaltenskontrolle mit dem System findet nicht statt.

## § 3 Was protokolliert wird

| Daten | Zweck | Speicherdauer |
| --- | --- | --- |
| Pseudonymisierte Nutzerkennung, Zeitpunkt, Frage, genutzte Dokumente, Antwort | Fehlersuche, Qualitätsverbesserung | {{f.ki.speicher_alt}} |
| Freigaben und Korrekturen von Auftragsentwürfen | Nachvollziehbarkeit von Geschäftsvorfällen | gesetzliche Aufbewahrungsfrist der Aufträge |
| Technische Systemprotokolle ohne Nutzerbezug | Betrieb und Sicherheit | 30 Tage |

Die Zuordnung der pseudonymisierten Kennung zu einer Person ist {{f.ki.zugriff}} möglich und nur bei Verdacht auf Missbrauch oder einem Sicherheitsvorfall.

## § 4 Auswertungen

Auswertungen (zum Beispiel Anzahl Anfragen, Korrekturquote) erfolgen nur zusammengefasst für Gruppen von mindestens {{f.ki.min_gruppe}}. Auswertungen über einzelne Beschäftigte und Ranglisten sind ausgeschlossen. Erkenntnisse aus den Protokollen dürfen nicht für arbeitsrechtliche Maßnahmen verwendet werden.

## § 5 Änderungen und Schulung

Neue Funktionen oder ein Wechsel des KI-Modells werden dem Betriebsrat vorher vorgestellt. Alle Nutzerinnen und Nutzer werden vor der ersten Nutzung geschult.

## § 6 Laufzeit

Die Vereinbarung tritt am 1. November 2025 in Kraft und kann mit einer Frist von drei Monaten zum Jahresende gekündigt werden.
