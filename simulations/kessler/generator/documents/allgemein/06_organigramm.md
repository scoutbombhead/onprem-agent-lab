+++
id = "allg-06"
title = "Organigramm"
format = "pdf"
version = "2026-01"
date = "2026-01-15"
owner = "Personal"
status = "gültig"
+++
# Organigramm der {{company.name}}

Stand: Januar 2026. Zentrale: {{company.phone}}; interne Durchwahlen dreistellig. Geschäftsführung: {{people.mkessler.name}}.

## Kaufmännischer und technischer Bereich

| Abteilung | Leitung | Mitarbeitende | Durchwahl |
| --- | --- | --- | --- |
| Geschäftsführung und Assistenz | {{people.mkessler.name}} | {{f.org.ma_gf}} | {{f.org.dw_gf}} |
| Vertrieb (Innen- und Außendienst) | {{people.vertriebsleiter.name}} | {{f.org.ma_vertrieb}} | {{f.org.dw_vertrieb}} |
| Qualitätsmanagement | {{people.anowak.name}} | {{f.org.ma_qualitaet}} | {{f.org.dw_qualitaet}} |
| Arbeitsvorbereitung und Konstruktion | {{people.produktionsleiter.name}} (kommissarisch) | {{f.org.ma_av}} | {{f.org.dw_produktion}} |
| Einkauf | {{people.kaufm.name}} | {{f.org.ma_einkauf}} | {{f.org.dw_buchhaltung}} |
| Finanzen und Verwaltung | {{people.kaufm.name}} | {{f.org.ma_finanzen}} | {{f.org.dw_buchhaltung}} |
| Personal | {{people.lschmidt.name}} | {{f.org.ma_personal}} | {{f.org.dw_personal}} |
| IT | {{people.itadmin.name}} | {{f.org.ma_it}} | {{f.org.dw_it}} |

## Produktion und Logistik

| Abteilung | Leitung | Mitarbeitende | Durchwahl |
| --- | --- | --- | --- |
| Produktion (Kaltumformung, Gewinderollen, Drehteile) | {{people.produktionsleiter.name}} | {{company.employees_production}} | {{f.org.dw_produktion}} |
| Lager und Versand | {{people.lagerleiter.name}} | {{company.employees_warehouse}} | {{f.org.dw_lager}} |

## Stabsstellen und Gremien

| Funktion | Person | Hinweis |
| --- | --- | --- |
| Fachkraft für Arbeitssicherheit | {{people.sifa.name}} | zugleich Schichtleiter Halle 1 |
| Datenschutzbeauftragte | {{people.dsb.name}} | extern, Sprechstunde nach Vereinbarung |
| Betriebsrat | {{people.pfischer.name}} (Vorsitz) | 7 Mitglieder |
| Produktionsplanung | {{people.jhuber.name}} | berichtet an {{people.produktionsleiter.name}} |
| Vertriebsinnendienst Auftragserfassung | {{people.syilmaz.name}} | berichtet an {{people.vertriebsleiter.name}} |
