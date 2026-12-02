"""
Mock-Systeme für den Incident-Triage-Agenten (Prototyp)
=======================================================

Simuliert die Unternehmenssysteme, die der n8n-Workflow per HTTP anspricht:

  * Matrix42 (Ticketsystem)  -> bearbeitete Tickets werden im Speicher + JSON-Datei gehalten
  * CMDB                     -> Blatt "CMDB" der Mock-Daten
  * Knowledge Base           -> Blatt "Knowledge Base"
  * Ticket-Archiv            -> Blatt "Ticket-Archiv"
  * Störungen / Monitoring   -> Blatt "Offene Tickets & Störungen"
  * Zuständigkeiten          -> Blatt "Zuständigkeiten"
  * Benachrichtigung         -> Test-Kanal (Datei benachrichtigungen.log)

Alle Daten kommen aus MockDaten_Incident_Triage_KI_Agent.xlsx (fiktiv).
Start:  python mock_systeme.py      (Port 8765)
Web:    http://127.0.0.1:8765/portal  ·  /servicedesk  ·  /api
"""
import json
import os
import sys
import threading
from datetime import datetime, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

if os.path.isdir(r"D:\KI-Tools\pylib"):  # lokale Bibliotheken (nur auf dem Entwicklungsrechner)
    sys.path.insert(0, r"D:\KI-Tools\pylib")
import openpyxl  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auswertung  # noqa: E402
import testmatrix  # noqa: E402
import oberflaeche  # noqa: E402  (Portal, Service-Desk-Ansicht, API)

BASIS = os.path.dirname(os.path.abspath(__file__))
EXCEL = auswertung.EXCEL
STATUS_DATEI = os.path.join(BASIS, "daten", "matrix42_tickets.json")
LOG_DATEI = os.path.join(BASIS, "daten", "benachrichtigungen.log")
PORT = int(os.environ.get("MOCK_PORT", "8765"))
TESTTAG = datetime(2026, 12, 7)  # Tag, an dem die Testtickets eingehen

LOCK = threading.Lock()
STATE = {"tickets": {}, "cmdb_down": False}


def _wert(v):
    if isinstance(v, datetime):
        return v.isoformat(timespec="minutes")
    if isinstance(v, time):
        return v.strftime("%H:%M")
    return v


def blatt(wb, name):
    ws = wb[name]
    zeilen = list(ws.iter_rows(values_only=True))
    kopf = [str(k).strip() if k is not None else f"col{i}" for i, k in enumerate(zeilen[0])]
    daten = []
    for z in zeilen[1:]:
        if not any(v is not None for v in z):
            continue
        daten.append({k: _wert(v) for k, v in zip(kopf, z)})
    return daten


def lade_daten():
    wb = openpyxl.load_workbook(EXCEL, data_only=True, read_only=True)
    d = {
        "cmdb": {r["Nutzer-ID"]: r for r in blatt(wb, "CMDB")},
        "kb": blatt(wb, "Knowledge Base"),
        "archiv": blatt(wb, "Ticket-Archiv"),
        "stoerungen": blatt(wb, "Offene Tickets & Störungen"),
        "zustaendigkeiten": blatt(wb, "Zuständigkeiten"),
    }
    # "Seit"-Uhrzeit der Störungen auf den Testtag beziehen
    for s in d["stoerungen"]:
        seit = str(s.get("Seit (Uhrzeit)") or "00:00")
        hh, mm = (seit.split(":") + ["0"])[:2]
        s["seit_iso"] = TESTTAG.replace(hour=int(hh), minute=int(mm)).isoformat(timespec="minutes")
    wb.close()
    return d


DATEN = lade_daten()


def speichern():
    os.makedirs(os.path.dirname(STATUS_DATEI), exist_ok=True)
    with open(STATUS_DATEI, "w", encoding="utf-8") as f:
        json.dump(STATE["tickets"], f, ensure_ascii=False, indent=2)


def laden():
    if os.path.exists(STATUS_DATEI):
        with open(STATUS_DATEI, encoding="utf-8") as f:
            STATE["tickets"] = json.load(f)


def passt_service(eintrag_service, service):
    if not service:
        return True
    a, b = (eintrag_service or "").lower(), service.lower()
    return a == b or a in b or b in a


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # ruhiger Log
        sys.stderr.write("[mock] " + (fmt % args) + "\n")

    def _antwort(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        url = urlparse(self.path)
        teile = [unquote(t) for t in url.path.strip("/").split("/") if t]
        q = {k: v[0] for k, v in parse_qs(url.query).items()}

        if oberflaeche.get(self, sys.modules[__name__], teile, q):
            return

        if teile == ["health"]:
            return self._antwort(200, {"ok": True})

        if teile[:1] == ["cmdb"] and len(teile) == 2:
            if STATE["cmdb_down"]:
                return self._antwort(503, {"fehler": "CMDB nicht erreichbar (simuliert)"})
            nutzer = DATEN["cmdb"].get(teile[1])
            if not nutzer:
                return self._antwort(404, {"fehler": f"Nutzer {teile[1]} nicht in der CMDB"})
            return self._antwort(200, nutzer)

        if teile == ["zustaendigkeiten"]:
            return self._antwort(200, {"zustaendigkeiten": DATEN["zustaendigkeiten"]})

        if teile == ["kontext"]:
            # Kontext für einen Service: KB, Archiv, Störungen, bereits bearbeitete Tickets
            service = q.get("service", "")
            with LOCK:
                tickets = list(STATE["tickets"].values())
            return self._antwort(200, {
                "kb": [a for a in DATEN["kb"] if passt_service(a.get("Service"), service)],
                "archiv": [a for a in DATEN["archiv"] if passt_service(a.get("Service"), service)],
                "stoerungen": [s for s in DATEN["stoerungen"] if passt_service(s.get("Service"), service)],
                "tickets": tickets,
            })

        if teile == ["testtickets"]:
            # Eingangsdaten der Testtickets aus dem Blatt "Tickets" (ohne SOLL-Werte)
            return self._antwort(200, {"tickets": auswertung.testtickets()})

        if teile == ["tickets"]:
            with LOCK:
                return self._antwort(200, {"tickets": list(STATE["tickets"].values())})

        if teile[:1] == ["tickets"] and len(teile) == 2:
            t = STATE["tickets"].get(teile[1])
            return self._antwort(200 if t else 404, t or {"fehler": "unbekannt"})

        return self._antwort(404, {"fehler": "unbekannter Pfad"})

    # --------------------------------------------------------------- POST
    def do_POST(self):
        url = urlparse(self.path)
        teile = [unquote(t) for t in url.path.strip("/").split("/") if t]
        body = self._body()

        if oberflaeche.post(self, sys.modules[__name__], teile, body):
            return

        if teile[:1] == ["tickets"] and len(teile) == 2:
            # Matrix42: Felder setzen / Ticket aktualisieren
            with LOCK:
                alt = STATE["tickets"].get(teile[1], {})
                verlauf = alt.get("verlauf", [])
                verlauf.append({k: body.get(k) for k in ("weg", "team", "prioritaet", "bearbeitet_um")})
                neu = {**alt, **body, "verlauf": verlauf}
                STATE["tickets"][teile[1]] = neu
                speichern()
            return self._antwort(200, {"ok": True, "ticket": teile[1]})

        if teile == ["notify"]:
            zeile = f"{datetime.now().isoformat(timespec='seconds')} | {json.dumps(body, ensure_ascii=False)}\n"
            os.makedirs(os.path.dirname(LOG_DATEI), exist_ok=True)
            with open(LOG_DATEI, "a", encoding="utf-8") as f:
                f.write(zeile)
            print("[Benachrichtigung]", body.get("betreff"), "->", body.get("an"), flush=True)
            return self._antwort(200, {"ok": True})

        if teile == ["admin", "reset"]:
            with LOCK:
                STATE["tickets"] = {}
                speichern()
            if os.path.exists(LOG_DATEI):
                os.remove(LOG_DATEI)
            return self._antwort(200, {"ok": True})

        if teile == ["admin", "cmdb"]:
            STATE["cmdb_down"] = bool(body.get("down"))
            return self._antwort(200, {"cmdb_down": STATE["cmdb_down"]})

        if teile == ["admin", "export"]:
            # Ergebnis-Excel mit IST-Spalten, Bewertung und Blatt "Auswertung" erzeugen
            with LOCK:
                ergebnisse = {k: v for k, v in STATE["tickets"].items() if k.startswith("T-")}
            if not ergebnisse:
                return self._antwort(400, {"fehler": "Noch keine bearbeiteten Testtickets"})
            modell = body.get("modell") or next(iter(ergebnisse.values())).get("modell") or "unbekannt"
            z = auswertung.schreibe_ergebnis(ergebnisse, modell, quelle=body.get("quelle", "n8n"))
            print("[Export]", z["excel"], flush=True)
            try:  # zusätzlich die Testmatrix im Format Testmatrix_Coaching3.xlsx
                z["testmatrix"] = testmatrix.erstelle(lauf=z["excel"])["datei"]
                print("[Export]", z["testmatrix"], flush=True)
            except Exception as e:  # noqa: BLE001
                z["testmatrix_fehler"] = str(e)
            return self._antwort(200, z)

        if teile == ["admin", "reload"]:
            global DATEN
            DATEN = lade_daten()
            return self._antwort(200, {"ok": True})

        return self._antwort(404, {"fehler": "unbekannter Pfad"})


if __name__ == "__main__":
    laden()
    print(f"Mock-Systeme laufen auf http://127.0.0.1:{PORT}  "
          f"(CMDB: {len(DATEN['cmdb'])} Nutzer, KB: {len(DATEN['kb'])} Artikel, "
          f"Archiv: {len(DATEN['archiv'])}, Störungen: {len(DATEN['stoerungen'])})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
