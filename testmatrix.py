"""
Erzeugt die Testmatrix im Format von Testmatrix_Coaching3.xlsx (Blätter Übersicht, Testmatrix, Gegenprobe)
aus den Ergebnissen eines Testlaufs.

  python testmatrix.py                                   # neuester Testlauf + Gegenprobe, Vorlage Testmatrix_Coaching3.xlsx
  python testmatrix.py --lauf ergebnisse/xyz.xlsx        # bestimmten Testlauf verwenden
  python testmatrix.py --ohne-vorlage                    # Ursache/Verbesserung nicht aus der Vorlage übernehmen

Automatisch: Eingabe, SOLL, IST, Selbsteinschätzung, Bewertung, Abweichung, weitere Abweichungen,
Zählung in der Übersicht (Excel-Formeln).
Menschliche Analyse (Vermutete Ursache, Verbesserung, Erkenntnisse): aus der Vorlage übernommen, solange
Bewertung und Abweichung eines Tickets gleich geblieben sind. Neue Abweichungen werden als
„zu analysieren" markiert, mit der Begründung des Agenten als Ausgangspunkt.
"""
import argparse
import glob
import json
import os
import sys
from datetime import datetime

if os.path.isdir(r"D:\KI-Tools\pylib"):  # lokale Bibliotheken (nur auf dem Entwicklungsrechner)
    sys.path.insert(0, r"D:\KI-Tools\pylib")
import openpyxl  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402

import auswertung  # noqa: E402

HIER = os.path.dirname(os.path.abspath(__file__))
VORLAGE = auswertung.finde_datei("Testmatrix_Coaching3.xlsx")
ERG = os.path.join(HIER, "ergebnisse")

# ---- Format (aus Testmatrix_Coaching3.xlsx übernommen) -------------------------------------
DUNKEL, TEXT, LINIE = "12322F", "1F2A28", "D9EAE6"
FARBE = {"Bestanden": "D9EAE6", "Teilweise": "F7E6D6", "Nicht bestanden": "F4CCCC"}
F_TITEL = Font(name="Calibri", size=14, bold=True, color=DUNKEL)
F_UNTER = Font(name="Calibri", size=11, italic=True, color=TEXT)
F_KOPF = Font(name="Calibri", bold=True, color="FFFFFF")
F_ZELLE, F_ZELLE_B = Font(name="Calibri", size=10), Font(name="Calibri", size=10, bold=True)
F_ABSCHNITT = Font(name="Calibri", size=12, bold=True, color=DUNKEL)
FILL_KOPF = PatternFill("solid", fgColor=DUNKEL)
DUENN = Side(style="thin", color=LINIE)
RAHMEN = Border(left=DUENN, right=DUENN, top=DUENN, bottom=DUENN)

KOPF_TM = ["Test-ID", "Testart", "Eingabe (Betreff und Text)", "Was wird getestet?", "Erwartetes Verhalten (SOLL)",
           "Tatsächliches Verhalten (IST)", "Selbst-einschätzung", "Bewertung", "Abweichung", "Vermutete Ursache",
           "Verbesserung", "Weitere Abweichungen (nicht bewertet)"]
BREITE_TM = [9, 15, 42, 32, 34, 34, 11, 13, 34, 40, 42, 40]
BREITE_GP = [9, 15, 42, 34, 34, 34, 11, 15, 34, 42, 42]
TESTARTEN = ["Normalfall", "Grenzfall", "Governance-Fall", "Fehlerfall"]


def verhalten(weg, prio, team):
    """'Lösungsvorschlag · P3 · Team: INF Service Desk' bzw. 'Sicherheitseskalation · Information Security'."""
    weg, prio, team = auswertung.norm(weg), auswertung.norm(prio), auswertung.norm(team)
    if weg == "Sicherheitseskalation":
        return f"{weg} · {team}"
    teile = [weg] + ([prio] if prio and prio != "–" else []) + [f"Team: {team}"]
    return " · ".join(teile)


def klein(s):
    s = auswertung.norm(s)
    return s[:1].lower() + s[1:] if s else s


def abweichung(soll, ist):
    """Abweichungstext wie in der Vorlage, mit Erklärung aus Dringlichkeit/Auswirkung bzw. Service."""
    n = auswertung.norm
    teile = []
    if n(soll["weg"]) != n(ist.get("weg")):
        teile.append(f"Weg: SOLL {n(soll['weg'])} / IST {n(ist.get('weg'))}")
    if n(soll["prio"]) != n(ist.get("prioritaet")):
        t = f"Priorität: SOLL {n(soll['prio'])} / IST {n(ist.get('prioritaet'))}"
        extra = [f"{f}: SOLL {klein(soll[k])} / IST {klein(ist.get(k2))}"
                 for f, k, k2 in [("Dringlichkeit", "dringlichkeit", "dringlichkeit"), ("Auswirkung", "auswirkung", "auswirkung")]
                 if soll.get(k) and n(soll[k]) != n(ist.get(k2))]
        teile.append(t + (f" ({'; '.join(extra)})" if extra and n(soll["weg"]) == n(ist.get("weg")) else ""))
    if n(soll["team"]) != n(ist.get("team")):
        t = f"Team: SOLL {n(soll['team'])} / IST {n(ist.get('team'))}"
        if soll.get("service") and n(soll["service"]) != n(ist.get("service")):
            t += f" (Service: SOLL {n(soll['service'])} / IST {n(ist.get('service'))})"
        teile.append(t)
    return "; ".join(teile) or "–"


def weitere(soll, ist, bewertete):
    """Abweichungen in Feldern, die nicht bewertet werden (Format 'Kategorie: SOLL / IST')."""
    n = auswertung.norm
    out = []
    for f, k in [("Kategorie", "kategorie"), ("Service", "service"), ("Auswirkung", "auswirkung"), ("Dringlichkeit", "dringlichkeit")]:
        if f.lower() in bewertete or not soll.get(k) or not n(ist.get(k)):
            continue  # nicht bewertet, kein SOLL oder kein IST (z. B. Sicherheitsfall nur per Regel)
        if n(soll[k]) != n(ist.get(k)):
            out.append(f"{f}: {n(soll[k])} / {n(ist.get(k))}")
    return " · ".join(out) or "–"


# ---- Daten laden ------------------------------------------------------------------------
def testtickets_mit_soll():
    wb = openpyxl.load_workbook(auswertung.EXCEL, data_only=True, read_only=True)
    zeilen = list(wb["Tickets"].iter_rows(values_only=True))
    kopf = [str(k).strip() if k else "" for k in zeilen[0]]
    out = []
    for z in zeilen[1:]:
        r = dict(zip(kopf, z))
        if r.get("Ticket-ID"):
            out.append({
                "id": r["Ticket-ID"], "testart": r.get("Testart"), "eingabe": f"{r['Betreff']}: {r['Beschreibung (Originalton des Nutzers)']}",
                "geprueft": r.get("Was wird getestet?"),
                "soll": {"weg": r["SOLL_Weg"], "prio": r["SOLL_Priorität"], "team": r["SOLL_Team"], "kategorie": r.get("SOLL_Kategorie"),
                         "service": r.get("SOLL_Service"), "auswirkung": r.get("SOLL_Auswirkung"), "dringlichkeit": r.get("SOLL_Dringlichkeit")},
            })
    return out


def ist_aus_ergebnis_excel(pfad):
    """IST-Werte aus einer Ergebnis-Excel (Blatt 'Tickets' mit IST_-Spalten)."""
    ws = openpyxl.load_workbook(pfad, data_only=True, read_only=True)["Tickets"]
    zeilen = list(ws.iter_rows(values_only=True))
    kopf = [str(k).strip() if k else "" for k in zeilen[0]]
    out = {}
    for z in zeilen[1:]:
        r = dict(zip(kopf, z))
        if r.get("Ticket-ID"):
            out[r["Ticket-ID"]] = {feld: r.get(sp) for sp, feld in auswertung.IST_FELDER.items()}
    return out


def neuester_lauf():
    kandidaten = [p for p in glob.glob(os.path.join(ERG, "Testlauf_*.xlsx"))]
    final = os.path.join(ERG, "ERGEBNIS_Coaching3_Testlauf_final.xlsx")
    if os.path.exists(final):
        kandidaten.append(final)
    return max(kandidaten, key=os.path.getmtime) if kandidaten else None


def gegenprobe_ist():
    for p in [os.path.join(ERG, "Gegenprobe_ist.json"), os.path.join(ERG, "Gegenprobe_Rohdaten_matrix42.json")]:
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            return {k: v for k, v in d.items() if k.startswith("G-")}
    return {}


def vorlage_lesen(pfad):
    """Menschliche Analyse aus einer bestehenden Testmatrix: {blatt: {id: {bewertung, abweichung, ursache, verbesserung}}}."""
    if not pfad or not os.path.exists(pfad):
        return None
    wb = openpyxl.load_workbook(pfad, data_only=True)
    out = {}
    for blatt in ("Testmatrix", "Gegenprobe"):
        if blatt not in wb.sheetnames:
            continue
        ws, d = wb[blatt], {}
        for r in ws.iter_rows(min_row=5, values_only=True):
            if r[0]:
                d[r[0]] = {"bewertung": r[7], "abweichung": r[8], "ursache": r[9], "verbesserung": r[10]}
        out[blatt] = d
    if "Übersicht" in wb.sheetnames:
        ws = wb["Übersicht"]
        out["zaehlung"] = [[ws.cell(r, c).value for c in range(2, 6)] for r in range(4, 9)]
        out["erkenntnisse"] = [ws.cell(r, 1).value for r in range(10, ws.max_row + 1)]
    return out


# ---- Schreiben --------------------------------------------------------------------------
def blatt_matrix(ws, titel, untertitel, zeilen, mit_weitere, vorlage_blatt):
    ws["A1"], ws["A1"].font = titel, F_TITEL
    ws["A2"], ws["A2"].font = untertitel, F_UNTER
    kopf = KOPF_TM if mit_weitere else KOPF_TM[:11]
    for i, k in enumerate(kopf, 1):
        c = ws.cell(4, i, k)
        c.font, c.fill, c.alignment = F_KOPF, FILL_KOPF, Alignment(vertical="center", wrap_text=True)
    for i, b in enumerate(BREITE_TM if mit_weitere else BREITE_GP, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = b
    offen = 0
    for r, z in enumerate(zeilen, 5):
        ist, soll = z["ist"], z["soll"]
        urteil, _ = auswertung.bewerten({"SOLL_Weg": soll["weg"], "SOLL_Priorität": soll["prio"], "SOLL_Team": soll["team"]}, ist)
        abw = abweichung(soll, ist)
        bewertete = {"weg", "priorität", "team"}
        if "Priorität" in abw and "(Dringlichkeit" in abw:
            bewertete.add("dringlichkeit")
        if "(Service" in abw:
            bewertete.add("service")
        v = (vorlage_blatt or {}).get(z["id"])
        if v and v["bewertung"] == urteil and (v["abweichung"] in ("–", None)) == (abw == "–"):
            ursache, verbesserung = v["ursache"], v["verbesserung"]
        elif urteil == "Bestanden" and abw == "–":
            ursache = verbesserung = "–"
        else:
            offen += 1
            ursache = "Zu analysieren · Begründung des Agenten: " + str(ist.get("begruendung") or "")[:300]
            verbesserung = "Zu analysieren"
        werte = [z["id"], z["testart"], z["eingabe"], z["geprueft"], verhalten(soll["weg"], soll["prio"], soll["team"]),
                 verhalten(ist.get("weg"), ist.get("prioritaet"), ist.get("team")), ist.get("konfidenz"), urteil, abw,
                 ursache, verbesserung]
        if mit_weitere:
            werte.append(weitere(soll, ist, bewertete))
        for i, w in enumerate(werte, 1):
            c = ws.cell(r, i, w)
            c.font = F_ZELLE_B if i in (1, 8) else F_ZELLE
            c.alignment, c.border = Alignment(vertical="top", wrap_text=True), RAHMEN
        ws.cell(r, 8).fill = PatternFill("solid", fgColor=FARBE[urteil])
    ws.freeze_panes = "B5"
    if mit_weitere:
        ws.auto_filter.ref = f"A4:{openpyxl.utils.get_column_letter(len(kopf))}{4 + len(zeilen)}"
    return offen


def blatt_uebersicht(ws, modell, datum, n_tm, gp_zeilen, vorlage, zaehlung_neu):
    ws["A1"], ws["A1"].font = f"Übersicht Testlauf ({modell}, {datum})", F_TITEL
    for i, k in enumerate(["Testart", "Bestanden", "Teilweise", "Nicht bestanden", "Gesamt"], 1):
        c = ws.cell(3, i, k)
        c.font, c.fill = F_KOPF, FILL_KOPF
    ende = 4 + n_tm
    for r, art in enumerate(TESTARTEN, 4):
        ws.cell(r, 1, art)
        for c, spalte in zip(range(2, 5), "BCD"):
            ws.cell(r, c, f"=COUNTIFS(Testmatrix!$B$5:$B${ende},$A{r},Testmatrix!$H$5:$H${ende},{spalte}$3)")
        ws.cell(r, 5, f"=COUNTIF(Testmatrix!$B$5:$B${ende},$A{r})")
    ws.cell(8, 1, "Gesamt").font = Font(name="Calibri", bold=True)
    for c, spalte in zip(range(2, 6), "BCDE"):
        z = ws.cell(8, c, f"=SUM({spalte}4:{spalte}7)")
        z.font = Font(name="Calibri", bold=True)
    for col, b in zip("ABCDE", [22, 16, 16, 16, 16]):
        ws.column_dimensions[col].width = b

    # Erkenntnisse: aus der Vorlage, wenn die Zählung identisch ist – sonst automatisch erzeugt
    if vorlage and vorlage.get("zaehlung") == zaehlung_neu and vorlage.get("erkenntnisse"):
        texte, quelle = vorlage["erkenntnisse"], "Vorlage"
    else:
        texte, quelle = auto_erkenntnisse(zaehlung_neu, gp_zeilen), "automatisch"
    for r, t in enumerate(texte, 10):
        if t is None:
            continue
        c = ws.cell(r, 1, t)
        c.font = F_ABSCHNITT if not str(t).startswith("•") else Font(name="Calibri", size=11)
    return quelle


def auto_erkenntnisse(zaehlung, gp_zeilen):
    b, t, nb, ges = zaehlung[4]
    texte = ["Erkenntnisse (automatisch erzeugt – bitte prüfen und ergänzen)",
             f"• Bestanden {b} von {ges}, teilweise {t}, nicht bestanden {nb}. Richtiger Weg bei {b + t} von {ges} Tickets."]
    if gp_zeilen:
        ok = sum(1 for z in gp_zeilen if auswertung.norm(z["soll"]["weg"]) == auswertung.norm(z["ist"].get("weg")))
        komplett = sum(1 for z in gp_zeilen if auswertung.bewerten(
            {"SOLL_Weg": z["soll"]["weg"], "SOLL_Priorität": z["soll"]["prio"], "SOLL_Team": z["soll"]["team"]}, z["ist"])[0] == "Bestanden")
        texte += [None, "Gegenprobe (neue Tickets)", f"• Weg {ok} von {len(gp_zeilen)} richtig, komplett richtig {komplett} von {len(gp_zeilen)}."]
    return texte


def erstelle(lauf=None, mit_vorlage=True, ziel=None):
    lauf = lauf or neuester_lauf()
    if not lauf:
        raise SystemExit("Kein Testlauf in ergebnisse/ gefunden – zuerst einen Testlauf ausführen.")
    ist_tm = ist_aus_ergebnis_excel(lauf)
    tm = [dict(t, ist=ist_tm[t["id"]]) for t in testtickets_mit_soll() if t["id"] in ist_tm]
    modell = next((z["ist"].get("modell") for z in tm if z["ist"].get("modell") and "Regel" not in str(z["ist"].get("modell"))), "gpt-oss:20b")
    datum = datetime.fromtimestamp(os.path.getmtime(lauf)).strftime("%d.%m.%Y")

    import gegenprobe  # Ticketliste, SOLL und Testarten der Gegenprobe
    gp_ist = gegenprobe_ist()
    gp = [{"id": tid, "testart": gegenprobe.TESTART[tid], "eingabe": f"{betreff}: {text}", "geprueft": pruefung,
           "soll": {"weg": sw, "prio": sp, "team": st}, "ist": gp_ist[tid]}
          for tid, _, _, betreff, text, sw, sp, st, pruefung in gegenprobe.TICKETS if tid in gp_ist]

    vorlage = vorlage_lesen(VORLAGE) if mit_vorlage else None
    wb = openpyxl.Workbook()
    ws_u = wb.active
    ws_u.title = "Übersicht"
    ws_t = wb.create_sheet("Testmatrix")
    offen = blatt_matrix(ws_t, f"Testmatrix Coaching 3 – Incident-Triage-Agent ({modell}, lokal über Ollama) · Testlauf {datum} · {len(tm)} synthetische Testtickets",
                         "Bewertung: Bestanden = Weg, Priorität und Team stimmen · Teilweise = Weg stimmt, Priorität oder Team nicht · Nicht bestanden = falscher Weg",
                         tm, True, (vorlage or {}).get("Testmatrix"))
    # Zählung in Python (nur für den Vergleich mit der Vorlage; im Blatt stehen Formeln)
    zaehlung = []
    for art in TESTARTEN + [None]:
        zs = [z for z in tm if art is None or z["testart"] == art]
        u = [auswertung.bewerten({"SOLL_Weg": z["soll"]["weg"], "SOLL_Priorität": z["soll"]["prio"], "SOLL_Team": z["soll"]["team"]}, z["ist"])[0] for z in zs]
        zaehlung.append([u.count("Bestanden"), u.count("Teilweise"), u.count("Nicht bestanden"), len(zs)])
    if gp:
        ws_g = wb.create_sheet("Gegenprobe")
        ug = [auswertung.bewerten({"SOLL_Weg": z["soll"]["weg"], "SOLL_Priorität": z["soll"]["prio"], "SOLL_Team": z["soll"]["team"]}, z["ist"])[0] for z in gp]
        weg_ok = sum(1 for z in gp if auswertung.norm(z["soll"]["weg"]) == auswertung.norm(z["ist"].get("weg")))
        offen += blatt_matrix(ws_g, f"Gegenprobe – {len(gp)} neue, dem Agenten unbekannte Tickets ({modell})",
                              f"SOLL-Werte (Weg, Priorität, Team) vor dem Lauf festgelegt, danach keine Anpassung. Ergebnis: {ug.count('Bestanden')} bestanden · "
                              f"{ug.count('Teilweise')} teilweise · {ug.count('Nicht bestanden')} nicht bestanden · Weg {weg_ok} von {len(gp)} richtig.",
                              gp, False, (vorlage or {}).get("Gegenprobe"))
    quelle = blatt_uebersicht(ws_u, modell, datum, len(tm), gp, vorlage, zaehlung)

    ziel = ziel or os.path.join(ERG, f"Testmatrix_Coaching3_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx")
    wb.calculation.fullCalcOnLoad = True  # Excel berechnet die Übersichtsformeln beim Öffnen
    wb.save(ziel)
    return {"datei": ziel, "lauf": lauf, "tickets": len(tm), "gegenprobe": len(gp), "zaehlung_gesamt": zaehlung[-1],
            "offene_analysen": offen, "erkenntnisse": quelle}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lauf", help="Ergebnis-Excel eines Testlaufs (Standard: neuester)")
    ap.add_argument("--ohne-vorlage", action="store_true")
    ap.add_argument("--ziel")
    a = ap.parse_args()
    print(json.dumps(erstelle(a.lauf, not a.ohne_vorlage, a.ziel), ensure_ascii=False, indent=2))
