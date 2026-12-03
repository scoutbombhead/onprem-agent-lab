+++
id = "qual-02"
title = "Prüfanweisung Wareneingang"
format = "docx"
version = "4.2"
date = "2025-05-12"
owner = "Qualitätsmanagement"
status = "gültig"
+++
# Prüfanweisung Wareneingang

Prüfanweisung PA-WE-01. Gilt für alle zugekauften Materialien und Handelswaren sowie für Teile, die von der externen Galvanik zurückkommen.

## 1. Ablauf

1. Lieferschein mit Bestellung vergleichen (Artikel, Menge, Charge).
2. Sichtprüfung der Verpackung auf Transportschäden.
3. Prüfungen nach Abschnitt 2 bis 4 durchführen und im ERP-Prüfprotokoll erfassen.
4. Freigabe durch Buchung in den Lagerbestand. Bei Abweichung Ware ins {{f.wareneingang.sperrlager}} und Meldung an das Qualitätsmanagement.

## 2. Walzdraht und Stangenmaterial

- Prüfung des Werkszeugnisses des Lieferanten (mindestens 3.1) auf Werkstoff, Abmessung und Charge.
- Stichprobe: {{f.wareneingang.draht_stichprobe}}, Durchmesser mit Bügelmessschraube.
- Ohne passendes Werkszeugnis wird kein Material freigegeben.

## 3. Handelsware (Dübel, zugekaufte Scheiben)

Stichprobe nach Losgröße: Sichtprüfung, Maßprüfung von 5 Teilen, Prüfung der Etiketten (Artikelnummer, EAN, Menge).

## 4. Edelstahl: Werkstoffverwechslungsprüfung

Bei allen Lieferungen aus Edelstahl A2 und A4 wird zusätzlich eine Röntgenfluoreszenzanalyse (RFA) mit dem Handspektrometer durchgeführt:

- Umfang: {{f.wareneingang.rfa_teile}}.
- A4 muss einen Molybdängehalt von {{f.wareneingang.mo_a4}} zeigen; A2 enthält kein nennenswertes Molybdän.
- Das Ergebnis wird mit Seriennummer des Geräts im Prüfprotokoll gespeichert. Für Aufträge mit Abnahmeprüfzeugnis 3.1 ist das RFA-Ergebnis Pflichtbestandteil der Dokumentation.

## 5. Rücklieferungen aus der Galvanik

Schichtdicke an 5 Teilen je Los mit dem Schichtdickenmessgerät prüfen (Sollwerte siehe Prüfanweisung Endprüfung). Bei Unterschreitung Los sperren und Galvanik reklamieren.
