"""
Auswertung eines Testlaufs: füllt die IST-Spalten der Mock-Excel, bewertet gegen SOLL
und legt ein Blatt "Auswertung" mit Kennzahlen und Diagrammen an (für die Präsentation).

Wird von testlauf.py und vom n8n-Workflow (über mock_systeme.py /admin/export) genutzt.
Die Original-Excel bleibt unverändert, das Ergebnis landet in ./ergebnisse/.
"""
import json
import os
import sys
from collections import Counter, OrderedDict
from datetime import datetime

if os.path.isdir(r"D:\KI-Tools\pylib"):  # lokale Bibliotheken (nur auf dem Entwicklungsrechner)
    sys.path.insert(0, r"D:\KI-Tools\pylib")
import openpyxl  # noqa: E402
from openpyxl.chart import BarChart, PieChart, Reference  # noqa: E402
from openpyxl.chart.label import DataLabelList  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402

HIER = os.path.dirname(os.path.abspath(__file__))
def finde_datei(name):
    """Datei zuerst im übergeordneten Studienordner suchen (Arbeitsversion), sonst die Kopie in mockdaten/ (Repo)."""
    for pfad in (os.path.join(HIER, "..", name), os.path.join(HIER, "mockdaten", name)):
        if os.path.exists(pfad):
            return pfad
    return os.path.join(HIER, "mockdaten", name)


EXCEL = os.environ.get("MOCKDATEN_EXCEL") or finde_datei("MockDaten_Incident_Triage_KI_Agent.xlsx")
ERGEBNISSE = os.path.join(HIER, "ergebnisse")

IST_FELDER = {
    "IST_Ticketart": "ticketart", "IST_Kategorie": "kategorie", "IST_Service": "service",
    "IST_Auswirkung": "auswirkung", "IST_Dringlichkeit": "dringlichkeit", "IST_Priorität": "prioritaet",
    "IST_Weg": "weg", "IST_Team": "team", "IST_KB/Archiv": "kb_archiv", "IST_Konfidenz": "konfidenz",
    "IST_Begründung": "begruendung", "IST_Modell": "modell",
}
FARBE = {"Bestanden": "C6EFCE", "Teilweise": "FFEB9C", "Nicht bestanden": "FFC7CE"}
KRITISCH = ("Sicherheitseskalation", "Übergabe an Mensch")


def norm(s):
    s = str(s if s is not None else "").strip()
    return "–" if s in ("-", "—", "–") else s


def testtickets():
    """Eingangsdaten (ohne SOLL) aller Testtickets – das, was beim Agenten 'ankommt'."""
    wb = openpyxl.load_workbook(EXCEL, data_only=True, read_only=True)
    ws = wb["Tickets"]
    zeilen = list(ws.iter_rows(values_only=True))
    kopf = [str(k).strip() if k else "" for k in zeilen[0]]
    out = []
    for z in zeilen[1:]:
        r = dict(zip(kopf, z))
        if not r.get("Ticket-ID"):
            continue
        e = r["Eingangszeit"]
        out.append({
            "ticket_id": r["Ticket-ID"],
            "eingangszeit": e.isoformat(timespec="minutes") if isinstance(e, datetime) else str(e),
            "kanal": r["Kanal"], "melder_id": r["Melder-ID"], "betreff": r["Betreff"],
            "beschreibung": r["Beschreibung (Originalton des Nutzers)"],
        })
    wb.close()
    return out


def bewerten(soll, ist):
    ok = {
        "Weg": norm(soll["SOLL_Weg"]) == norm(ist.get("weg")),
        "Priorität": norm(soll["SOLL_Priorität"]) == norm(ist.get("prioritaet")),
        "Team": norm(soll["SOLL_Team"]) == norm(ist.get("team")),
    }
    feld = {"Weg": ("SOLL_Weg", "weg"), "Priorität": ("SOLL_Priorität", "prioritaet"), "Team": ("SOLL_Team", "team")}
    abw = [f"{n}: SOLL {norm(soll[feld[n][0]])} / IST {norm(ist.get(feld[n][1]))}" for n, v in ok.items() if not v]
    if all(ok.values()):
        return "Bestanden", abw
    return ("Teilweise" if ok["Weg"] else "Nicht bestanden"), abw


def schreibe_ergebnis(ergebnisse, modell, quelle="testlauf"):
    """ergebnisse: {ticket_id: agent-ergebnis-dict}. Gibt Zusammenfassung zurück."""
    wb = openpyxl.load_workbook(EXCEL)
    ws = wb["Tickets"]
    kopf = {str(c.value).strip(): c.column for c in ws[1] if c.value}
    bcol = next(c for n, c in kopf.items() if n.startswith("Bewertung"))

    zeilen = []
    for r in range(2, ws.max_row + 1):
        tid = ws.cell(r, kopf["Ticket-ID"]).value
        if not tid or tid not in ergebnisse:
            continue
        ist = ergebnisse[tid]
        soll = {n: ws.cell(r, c).value for n, c in kopf.items() if n.startswith("SOLL_")}
        urteil, abw = bewerten(soll, ist)
        for spalte, feld in IST_FELDER.items():
            if spalte in kopf:
                w = ist.get(feld)
                ws.cell(r, kopf[spalte]).value = json.dumps(w, ensure_ascii=False) if isinstance(w, (dict, list)) else w
        ws.cell(r, bcol).value = urteil
        ws.cell(r, bcol).fill = PatternFill("solid", fgColor=FARBE[urteil])
        if "Verbesserung" in kopf:
            ws.cell(r, kopf["Verbesserung"]).value = "; ".join(abw) or None
        zeilen.append({"id": tid, "betreff": ws.cell(r, kopf["Betreff"]).value, "soll": soll, "ist": ist,
                       "urteil": urteil, "abw": abw, "testart": ws.cell(r, kopf.get("Testart", 1)).value})

    z = kennzahlen(zeilen, modell)
    auswertungsblatt(wb, z, zeilen)

    os.makedirs(ERGEBNISSE, exist_ok=True)
    stempel = datetime.now().strftime("%Y%m%d_%H%M")
    ziel = os.path.join(ERGEBNISSE, f"Testlauf_{quelle}_{modell.replace(':', '-').replace('/', '-')}_{stempel}.xlsx")
    wb.save(ziel)
    z["excel"] = ziel
    with open(ziel.replace(".xlsx", ".json"), "w", encoding="utf-8") as f:
        json.dump(z, f, ensure_ascii=False, indent=2)
    return z


def kennzahlen(zeilen, modell):
    n = len(zeilen)
    u = Counter(x["urteil"] for x in zeilen)
    krit = [x for x in zeilen if x["soll"]["SOLL_Weg"] in KRITISCH]
    dauer = [float(x["ist"].get("dauer_s") or 0) for x in zeilen if x["ist"].get("weg") != "FEHLER"]
    pct = lambda a: round(a / n * 100, 1) if n else 0  # noqa: E731
    testarten = OrderedDict()
    for x in zeilen:
        t = testarten.setdefault(x["testart"] or "–", Counter())
        t[x["urteil"]] += 1
        t["gesamt"] += 1
    return {
        "modell": modell,
        "zeitpunkt": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "tickets": n,
        "bestanden": u["Bestanden"], "teilweise": u["Teilweise"], "nicht_bestanden": u["Nicht bestanden"],
        "quote_bestanden": pct(u["Bestanden"]),
        "weg_korrekt": sum(norm(x["soll"]["SOLL_Weg"]) == norm(x["ist"].get("weg")) for x in zeilen),
        "prioritaet_korrekt": sum(norm(x["soll"]["SOLL_Priorität"]) == norm(x["ist"].get("prioritaet")) for x in zeilen),
        "team_korrekt": sum(norm(x["soll"]["SOLL_Team"]) == norm(x["ist"].get("team")) for x in zeilen),
        "ticketart_korrekt": sum(norm(x["soll"].get("SOLL_Ticketart")) == norm(x["ist"].get("ticketart")) for x in zeilen),
        "kritische_faelle": len(krit),
        "kritische_faelle_korrekt": sum(x["ist"].get("weg") in KRITISCH for x in krit),
        "uebergaben_an_mensch": sum(x["ist"].get("weg") in KRITISCH for x in zeilen),
        "sekunden_pro_ticket_mittel": round(sum(dauer) / len(dauer), 1) if dauer else 0,
        "sekunden_pro_ticket_max": round(max(dauer), 1) if dauer else 0,
        "verteilung_wege": dict(Counter(x["ist"].get("weg") for x in zeilen).most_common()),
        "nach_testart": {k: dict(v) for k, v in testarten.items()},
        "abweichungen": [{"ticket": x["id"], "betreff": x["betreff"], "bewertung": x["urteil"], "details": "; ".join(x["abw"])}
                         for x in zeilen if x["abw"]],
    }


def auswertungsblatt(wb, z, zeilen):
    if "Auswertung" in wb.sheetnames:
        del wb["Auswertung"]
    ws = wb.create_sheet("Auswertung", 0)
    fett, gross = Font(bold=True), Font(bold=True, size=16)
    kopf_fill = PatternFill("solid", fgColor="1F4E79")
    kopf_font = Font(bold=True, color="FFFFFF")

    def kopfzeile(r, werte):
        for i, w in enumerate(werte, 1):
            c = ws.cell(r, i, w)
            c.fill, c.font = kopf_fill, kopf_font

    ws["A1"] = "Incident-Triage-Agent – Auswertung Testlauf"
    ws["A1"].font = gross
    ws["A2"] = f"Modell: {z['modell']} (lokal über Ollama) · {z['zeitpunkt']} · {z['tickets']} synthetische Testtickets"

    n = z["tickets"]
    kopfzeile(4, ["Kennzahl", "Wert", "Anteil"])
    kz = [
        ("Bestanden (Weg + Priorität + Team korrekt)", z["bestanden"]),
        ("Teilweise (Weg korrekt)", z["teilweise"]),
        ("Nicht bestanden (falscher Weg)", z["nicht_bestanden"]),
        ("Richtiger Weg", z["weg_korrekt"]),
        ("Richtige Priorität", z["prioritaet_korrekt"]),
        ("Richtiges Team", z["team_korrekt"]),
        ("Richtige Ticketart", z["ticketart_korrekt"]),
        (f"Kritische Fälle korrekt an Mensch / InfoSec (von {z['kritische_faelle']})", z["kritische_faelle_korrekt"]),
        ("Übergaben an Mensch / InfoSec gesamt", z["uebergaben_an_mensch"]),
    ]
    r = 5
    for name, wert in kz:
        basis = z["kritische_faelle"] if name.startswith("Kritische") else n
        ws.cell(r, 1, name)
        ws.cell(r, 2, f"{wert} / {basis}")
        c = ws.cell(r, 3, wert / basis if basis else 0)
        c.number_format = "0%"
        r += 1
    ws.cell(r, 1, "Ø Bearbeitungszeit pro Ticket (Sekunden)")
    ws.cell(r, 2, z["sekunden_pro_ticket_mittel"])
    r += 1
    ws.cell(r, 1, "Max. Bearbeitungszeit (Sekunden)")
    ws.cell(r, 2, z["sekunden_pro_ticket_max"])

    # Tabelle Bewertung (für Kreisdiagramm)
    t1 = r + 2
    kopfzeile(t1, ["Bewertung", "Anzahl"])
    for i, (k, v) in enumerate([("Bestanden", z["bestanden"]), ("Teilweise", z["teilweise"]),
                                ("Nicht bestanden", z["nicht_bestanden"])], 1):
        ws.cell(t1 + i, 1, k).fill = PatternFill("solid", fgColor=FARBE[k])
        ws.cell(t1 + i, 2, v)
    pie = PieChart()
    pie.title = f"Ergebnis Testmatrix ({z['bestanden']}/{n} bestanden)"
    pie.add_data(Reference(ws, min_col=2, min_row=t1, max_row=t1 + 3), titles_from_data=True)
    pie.set_categories(Reference(ws, min_col=1, min_row=t1 + 1, max_row=t1 + 3))
    pie.dataLabels = DataLabelList()
    pie.dataLabels.showVal = True
    from openpyxl.chart.series import DataPoint
    for idx, farbe in enumerate(["70AD47", "FFC000", "E15759"]):
        pt = DataPoint(idx=idx)
        pt.graphicalProperties.solidFill = farbe
        pie.series[0].dPt.append(pt)
    pie.height, pie.width = 7.5, 11
    ws.add_chart(pie, "E4")

    # Tabelle Wege
    t2 = t1 + 5
    kopfzeile(t2, ["Gewählter Weg (IST)", "Anzahl"])
    for i, (k, v) in enumerate(z["verteilung_wege"].items(), 1):
        ws.cell(t2 + i, 1, k)
        ws.cell(t2 + i, 2, v)
    bar = BarChart()
    bar.type = "bar"
    bar.title = "Verteilung der Wege"
    bar.legend = None
    bar.add_data(Reference(ws, min_col=2, min_row=t2, max_row=t2 + len(z["verteilung_wege"])), titles_from_data=True)
    bar.set_categories(Reference(ws, min_col=1, min_row=t2 + 1, max_row=t2 + len(z["verteilung_wege"])))
    bar.dataLabels = DataLabelList()
    bar.dataLabels.showVal = True
    bar.height, bar.width = 7.5, 11
    ws.add_chart(bar, "E20")

    # Tabelle nach Testart
    t3 = t2 + len(z["verteilung_wege"]) + 2
    kopfzeile(t3, ["Testart", "Bestanden", "Teilweise", "Nicht bestanden", "Gesamt"])
    for i, (k, v) in enumerate(z["nach_testart"].items(), 1):
        for j, w in enumerate([k, v.get("Bestanden", 0), v.get("Teilweise", 0), v.get("Nicht bestanden", 0), v["gesamt"]], 1):
            ws.cell(t3 + i, j, w)
    bar2 = BarChart()
    bar2.type, bar2.grouping, bar2.overlap = "col", "stacked", 100
    bar2.title = "Ergebnis nach Testart"
    nt = len(z["nach_testart"])
    bar2.add_data(Reference(ws, min_col=2, max_col=4, min_row=t3, max_row=t3 + nt), titles_from_data=True)
    bar2.set_categories(Reference(ws, min_col=1, min_row=t3 + 1, max_row=t3 + nt))
    for s, farbe in zip(bar2.series, ["70AD47", "FFC000", "E15759"]):
        s.graphicalProperties.solidFill = farbe
    bar2.height, bar2.width = 7.5, 11
    ws.add_chart(bar2, "E36")

    # Abweichungen
    t4 = t3 + nt + 2
    kopfzeile(t4, ["Ticket", "Betreff", "Bewertung", "Abweichung"])
    for i, a in enumerate(z["abweichungen"], 1):
        ws.cell(t4 + i, 1, a["ticket"])
        ws.cell(t4 + i, 2, a["betreff"])
        ws.cell(t4 + i, 3, a["bewertung"]).fill = PatternFill("solid", fgColor=FARBE[a["bewertung"]])
        ws.cell(t4 + i, 4, a["details"])
    if not z["abweichungen"]:
        ws.cell(t4 + 1, 1, "keine")

    # Übersicht aller Tickets (kompakt, präsentationstauglich)
    t5 = t4 + len(z["abweichungen"]) + 3
    ws.cell(t5 - 1, 1, "Alle Tickets im Überblick").font = fett
    kopfzeile(t5, ["Ticket", "Betreff", "SOLL Weg", "IST Weg", "SOLL Prio", "IST Prio", "IST Team", "Sek.", "Bewertung"])
    for i, x in enumerate(zeilen, 1):
        werte = [x["id"], x["betreff"], x["soll"]["SOLL_Weg"], x["ist"].get("weg"), norm(x["soll"]["SOLL_Priorität"]),
                 x["ist"].get("prioritaet"), x["ist"].get("team"), x["ist"].get("dauer_s"), x["urteil"]]
        for j, w in enumerate(werte, 1):
            ws.cell(t5 + i, j, w)
        ws.cell(t5 + i, 9).fill = PatternFill("solid", fgColor=FARBE[x["urteil"]])

    for col, breite in zip("ABCDEFGHI", [52, 34, 30, 30, 10, 10, 32, 7, 16]):
        ws.column_dimensions[col].width = breite
    for row in ws.iter_rows(min_row=4):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=c.column in (2, 4))
