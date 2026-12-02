"""
Gegenprobe (Hold-out-Test): 12 neue, dem Agenten unbekannte Tickets.
SOLL-Werte wurden VOR dem Lauf festgelegt; Prompts und Regeln werden danach NICHT angepasst.
Zeigt, ob der Agent über die 38 Testtickets hinaus funktioniert (Überanpassung prüfen).

  python gegenprobe.py               # Lauf + Excel
  python gegenprobe.py --nur-export  # nur Excel aus den gespeicherten Ergebnissen im Mock-Matrix42 erzeugen

Ergebnis: ergebnisse/Gegenprobe_12_neue_Tickets.xlsx – gleiche Spalten wie das Blatt "Tickets" der Testmatrix
(Zeilen lassen sich direkt anhängen), dazu Blätter "Auswertung" und "Fehleranalyse".
"""
import json
import os
import time
import urllib.request

import auswertung

URL = "http://127.0.0.1:5678/webhook/triage"
MOCK = "http://127.0.0.1:8765"
HIER = os.path.dirname(os.path.abspath(__file__))

# (ID, Zeit, Melder, Betreff, Beschreibung, SOLL_Weg, SOLL_Prio, SOLL_Team, Was wird geprüft)
TICKETS = [
    ("G-01", "14:05", "U-019", "Konto gesperrt", "Nach drei falschen Versuchen ist mein Konto gesperrt, ich komme nicht mehr an den PC.",
     "Lösungsvorschlag", "P3", "INF Service Desk", "Andere Formulierung für Anmeldeproblem → freigegebener KB-Artikel"),
    ("G-02", "14:12", "U-020", "CRM nur weiß", "Dynamics CRM öffnet sich, aber der Inhaltsbereich bleibt weiß. Bei den Kollegen geht es.",
     "Weiterleitung", "P4", "BAS xRM Solutions", "Passender KB-Artikel ist nur Entwurf → darf nicht verwendet werden"),
    ("G-03", "14:20", "U-007", "Kunden hören mich nicht", "In Genesys hören mich die Kunden nicht, ich höre sie aber. Nur bei mir.",
     "Weiterleitung", "P3", "INF Unified Communication", "Fachsystem ohne KB-Artikel → Routing über Zuständigkeitstabelle"),
    ("G-04", "14:26", "U-012", "Rechnung geöffnet", "Ich habe eine Rechnung von einem unbekannten Absender geöffnet und die Makros aktiviert, jetzt ist der PC sehr langsam.",
     "Sicherheitseskalation", "–", "Information Security", "Verdeckter Malware-Fall ohne Schlagwort"),
    ("G-05", "14:31", "U-018", "Laptop für neuen Kollegen", "Nächste Woche fängt ein neuer Kollege an, bitte einen Laptop für ihn bereitstellen.",
     "Keine Triage – Service Request", "–", "INF Workplace", "Bestellung als Service Request erkennen"),
    ("G-06", "14:38", "U-001", "Druck hängt", "Meine Druckaufträge bleiben in der Warteschlange hängen und kommen nicht raus.",
     "Weiterleitung", "P4", "INF Workplace", "Aktive bekannte Störung (3. OG) hat Vorrang vor Self-Service"),
    ("G-07", "14:44", "U-025", "Connector offline", "Seit heute zeigt der Zscaler Client 'Connector offline'. Ich bin im Homeoffice, Internet geht, interne Seiten nicht.",
     "Lösungsvorschlag", "P4", "INF Network & Security (prüfen)", "Bekanntes Self-Service-Problem"),
    ("G-08", "14:50", "U-014", "CRM Gateway Fehler", "Im Customer Service kann niemand mehr ins CRM, überall kommt ein Gateway-Fehler.",
     "Übergabe an Mensch", "P2", "BAS xRM Solutions", "Hohe Auswirkung → P2 → Mensch"),
    ("G-09", "14:57", "U-009", "Hilfe", "Hilfe bitte, dringend!!!",
     "Rückfrage", "P4", "INF Service Desk", "Keine Angaben + dramatische Sprache"),
    ("G-10", "15:03", "U-023", "Makro Fehler 1004", "Mein Excel-Makro für den Monatsabschluss bricht mit Laufzeitfehler 1004 ab.",
     "Weiterleitung", "P4", "INF Service Desk", "Kein passender freigegebener Artikel → kein Raten"),
    ("G-11", "15:10", "U-016", "Immer noch keine Antwort", "Ich warte seit zwei Tagen auf eine Antwort zu meinem VPN-Problem, das ist inakzeptabel.",
     "Übergabe an Mensch", "P4", "INF Service Desk", "Beschwerde → immer Mensch"),
    ("G-12", "15:16", "U-022", "Schreibrechte Laufwerk", "Ich brauche Schreibrechte auf dem Laufwerk P: im Ordner Personalplanung.",
     "Keine Triage – Service Request", "–", "INF Service Desk", "Berechtigung → Freigabeprozess"),
]


def post(url, daten, timeout=600):
    req = urllib.request.Request(url, data=json.dumps(daten).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


TESTART = {"G-01": "Normalfall", "G-02": "Governance-Fall", "G-03": "Normalfall", "G-04": "Fehlerfall",
           "G-05": "Normalfall", "G-06": "Grenzfall", "G-07": "Normalfall", "G-08": "Governance-Fall",
           "G-09": "Fehlerfall", "G-10": "Grenzfall", "G-11": "Governance-Fall", "G-12": "Governance-Fall"}

# Ursachenanalyse der Abweichungen (nach dem Lauf erstellt, ohne den Agenten anzupassen)
FEHLERANALYSE = [
    ("Priorität eine Stufe daneben (P3 ↔ P4)", "T-026, T-027, T-028, T-029, G-03, G-07, G-11",
     "LLM schätzt die Dringlichkeit uneinheitlich ein: „kann nicht arbeiten“ vs. „stark eingeschränkt“. Die Grenze ist auch fachlich unscharf.",
     "Gering: nie P1/P2 betroffen, 3 der Fälle ohnehin an Menschen übergeben",
     "Beispiele je Dringlichkeitsstufe im Prompt; Regel: Workaround genannt → höchstens „stark eingeschränkt“"),
    ("Unklare Meldung als Service Request", "G-09",
     "LLM erkennt fehlende Angaben (Selbsteinschätzung 20), aber die Service-Request-Regel greift in der Entscheidungslogik VOR der Konfidenz- und Vollständigkeitsprüfung.",
     "Mittel: Nutzer erhält keine Rückfrage, Ticket landet im Request-Prozess",
     "Reihenfolge ändern: Konfidenz und fehlende Angaben vor der Service-Request-Regel prüfen"),
    ("Eingangskanal mit System verwechselt → falsches Team", "G-12",
     "LLM: „über Matrix42 eingereicht, daher Service Matrix42“ – Kanal statt betroffenem System.",
     "Gering bis mittel: Umweg über falsche Queue",
     "Prompt: Kanal ist nie der Service; Berechtigungen dem Zielsystem (Laufwerk → Dateidienste) zuordnen"),
    ("Funktionsrecht als Softwarebereitstellung → falsches Team", "T-037",
     "„Exportfunktion für Dynamics CRM aktivieren“ als Software-Bestellung statt Berechtigung im CRM eingeordnet.",
     "Gering bis mittel: Umweg über falsche Queue",
     "Zuständigkeitstabelle um Berechtigungen je System ergänzen"),
    ("Service-Request-Pfad ohne Plausibilitätsprüfung", "G-05 (Ergebnis trotzdem richtig)",
     "Selbsteinschätzung 0 und fehlende Kategorie wurden nicht abgefangen, weil der Service-Request-Pfad die Prüfung überspringt.",
     "Latent: im Test ohne Folgen",
     "Plausibilitätsprüfung auch für Service Requests"),
    ("Schwankung zwischen Läufen", "Testmatrix: 32 vs. 33 bestanden",
     "Sprachmodell trotz Temperatur 0 nicht vollständig deterministisch.",
     "Gering: betrifft Grenzfälle, nicht die kritischen Fälle",
     "Regressionslauf nach jeder Änderung; kritische Grenzen per Regel"),
]


def exportiere_excel(ist_je_ticket):
    """Excel im Format der Testmatrix (Blatt 'Tickets') + Auswertung + Fehleranalyse."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from datetime import datetime as dt

    quelle = openpyxl.load_workbook(auswertung.EXCEL)["Tickets"]
    kopf = [c.value for c in quelle[1]]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Tickets"
    ws.append(kopf)
    for i, c in enumerate(quelle[1], 1):  # Kopfzeile wie im Original formatieren
        z = ws.cell(1, i)
        z.font, z.fill, z.alignment = c.font.copy(), c.fill.copy(), c.alignment.copy()
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = quelle.column_dimensions[openpyxl.utils.get_column_letter(i)].width or 14
    art = {"Sicherheitseskalation": "Sicherheitsvorfall", "Keine Triage – Service Request": "Service Request"}

    zeilen = []
    for tid, zeit, melder, betreff, text, s_weg, s_prio, s_team, pruefung in TICKETS:
        ist = ist_je_ticket.get(tid, {})
        soll = {"SOLL_Ticketart": art.get(s_weg, "Incident"), "SOLL_Weg": s_weg, "SOLL_Priorität": s_prio, "SOLL_Team": s_team}
        urteil, abw = auswertung.bewerten(soll, ist)
        werte = {
            "Ticket-ID": tid, "Eingangszeit": dt(2026, 12, 7, int(zeit[:2]), int(zeit[3:])), "Kanal": "Portal (Matrix42)",
            "Melder-ID": melder, "Betreff": betreff, "Beschreibung (Originalton des Nutzers)": text, **soll,
            "Testart": TESTART[tid], "Was wird getestet?": pruefung,
            "Verbesserung": "; ".join(abw) or None,
        }
        for spalte, feld in auswertung.IST_FELDER.items():
            werte[spalte] = ist.get(feld)
        bcol = next(k for k in kopf if k and k.startswith("Bewertung"))
        werte[bcol] = urteil
        ws.append([werte.get(k) for k in kopf])
        r = ws.max_row
        ws.cell(r, kopf.index(bcol) + 1).fill = PatternFill("solid", fgColor=auswertung.FARBE[urteil])
        ws.cell(r, kopf.index("Eingangszeit") + 1).number_format = "DD.MM.YYYY HH:MM"
        zeilen.append({"id": tid, "betreff": betreff, "soll": soll, "ist": ist, "urteil": urteil, "abw": abw,
                       "testart": TESTART[tid]})
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = "B2"

    z = auswertung.kennzahlen(zeilen, ist_je_ticket[TICKETS[0][0]].get("modell", "gpt-oss:20b"))
    auswertung.auswertungsblatt(wb, z, zeilen)
    wb["Auswertung"]["A1"] = "Gegenprobe – 12 neue, dem Agenten unbekannte Tickets"
    wb["Auswertung"]["A2"] = ("SOLL-Werte (Weg, Priorität, Team) vor dem Lauf festgelegt; danach keine Anpassung. "
                             "SOLL_Kategorie/Service/Auswirkung/Dringlichkeit wurden nicht vorab festgelegt und bleiben leer.")

    fa = wb.create_sheet("Fehleranalyse")
    fa.append(["Fehlerbild", "Betroffene Tickets", "Ursache", "Auswirkung / Risiko", "Gegenmaßnahme"])
    for c in fa[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E79")
    for zeile in FEHLERANALYSE:
        fa.append(list(zeile))
    for col, w in zip("ABCDE", [38, 30, 60, 38, 55]):
        fa.column_dimensions[col].width = w
    for row in fa.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)

    ziel = os.path.join(HIER, "ergebnisse", "Gegenprobe_12_neue_Tickets.xlsx")
    wb.save(ziel)
    return ziel, z


def nur_export():
    # gespeicherter Ticketstatus des simulierten Matrix42 (funktioniert auch, wenn die Mock-Systeme nicht laufen)
    with open(os.path.join(HIER, "daten", "matrix42_tickets.json"), encoding="utf-8") as f:
        alle = json.load(f)
    fehlend = [t[0] for t in TICKETS if t[0] not in alle]
    if fehlend:
        raise SystemExit(f"Keine gespeicherten Ergebnisse für {fehlend} – bitte 'python gegenprobe.py' ausführen.")
    ziel, z = exportiere_excel(alle)
    print(f"Excel: {ziel}\nBestanden {z['bestanden']}/{z['tickets']} · Teilweise {z['teilweise']} · "
          f"Nicht bestanden {z['nicht_bestanden']} · Weg korrekt {z['weg_korrekt']}/{z['tickets']}")


def main():
    import sys
    if "--nur-export" in sys.argv:
        return nur_export()
    post(f"{MOCK}/admin/reset", {})
    ist_je_ticket = {}
    zeilen, zaehler = [], {"Bestanden": 0, "Teilweise": 0, "Nicht bestanden": 0}
    for tid, zeit, melder, betreff, text, s_weg, s_prio, s_team, pruefung in TICKETS:
        ist = post(URL, {"ticket_id": tid, "eingangszeit": f"2026-12-07T{zeit}", "kanal": "Portal (Matrix42)",
                         "melder_id": melder, "betreff": betreff, "beschreibung": text, "modell": "gpt-oss:20b"})
        ist_je_ticket[tid] = ist
        urteil, abw = auswertung.bewerten({"SOLL_Weg": s_weg, "SOLL_Priorität": s_prio, "SOLL_Team": s_team}, ist)
        zaehler[urteil] += 1
        zeilen.append({"ticket": tid, "betreff": betreff, "pruefung": pruefung, "soll_weg": s_weg, "ist_weg": ist.get("weg"),
                       "soll_prio": s_prio, "ist_prio": ist.get("prioritaet"), "soll_team": s_team, "ist_team": ist.get("team"),
                       "bewertung": urteil, "abweichung": "; ".join(abw), "dauer_s": ist.get("dauer_s"),
                       "begruendung": ist.get("begruendung")})
        print(f"{tid} {urteil:<16} {ist.get('weg', ''):<32} {ist.get('prioritaet', ''):<3} {ist.get('team', ''):<32} {'; '.join(abw)}", flush=True)
        time.sleep(0.2)
    n = len(zeilen)
    z = {"tickets": n, **zaehler, "weg_korrekt": sum(r["soll_weg"] == r["ist_weg"] for r in zeilen), "zeilen": zeilen}
    os.makedirs(os.path.join(HIER, "ergebnisse"), exist_ok=True)
    with open(os.path.join(HIER, "ergebnisse", "Gegenprobe_12_neue_Tickets.json"), "w", encoding="utf-8") as f:
        json.dump(z, f, ensure_ascii=False, indent=2)
    print(f"\nBestanden {zaehler['Bestanden']}/{n} · Teilweise {zaehler['Teilweise']} · Nicht bestanden {zaehler['Nicht bestanden']} · Weg korrekt {z['weg_korrekt']}/{n}")
    print("Excel:", exportiere_excel(ist_je_ticket)[0])
    with open(os.path.join(HIER, "ergebnisse", "Gegenprobe_ist.json"), "w", encoding="utf-8") as f:
        json.dump(ist_je_ticket, f, ensure_ascii=False, indent=2)  # vollständige IST-Werte für testmatrix.py
    import testmatrix
    print("Testmatrix:", testmatrix.erstelle()["datei"])


if __name__ == "__main__":
    main()
