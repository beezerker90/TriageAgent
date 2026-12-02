"""
Web-Oberfläche und API für den Prototyp (läuft im Server von mock_systeme.py, Port 8765)

  /                 Startseite mit Links
  /portal           Self-Service-Portal: Mitarbeitende erstellen Tickets, sehen Antworten, beantworten Rückfragen
  /servicedesk      Service-Desk-Ansicht: Einordnung, Begründung und Regelpfad des Agenten; übernehmen oder korrigieren
  /api              Übersicht der API-Endpunkte (JSON)

Ein neues Ticket wird im simulierten Matrix42 angelegt und im Hintergrund an den n8n-Agenten geschickt
(Webhook). Der Agent schreibt sein Ergebnis wie gewohnt per /tickets/<id> zurück.
"""
import json
import os
import threading
import urllib.request
from datetime import datetime

WEBHOOK = os.environ.get("N8N_WEBHOOK", "http://127.0.0.1:5678/webhook/triage")
MODELL = os.environ.get("AGENT_MODELL", "gpt-oss:20b")
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
KRITISCH = ("Übergabe an Mensch", "Sicherheitseskalation")

API_DOKU = {
    "GET /api/nutzer": "Melder aus der CMDB (für das Portal)",
    "GET /api/stammdaten": "Wege, Prioritäten und Teams (für Korrekturen)",
    "GET /api/tickets[?melder=U-001][&queue=mensch|automatisch|erledigt]": "Tickets mit Agent-Ergebnis",
    "GET /api/tickets/<id>": "Ein Ticket mit Details (KB-Artikel, Benachrichtigungen)",
    "GET /api/kennzahlen": "Kennzahlen für den Service Desk",
    "POST /api/tickets": "Neues Ticket {melder_id, betreff, beschreibung} → Agent bewertet im Hintergrund",
    "POST /api/tickets/<id>/antwort": "Antwort des Nutzers auf eine Rückfrage {text} → Agent bewertet erneut",
    "POST /api/tickets/<id>/nicht-geholfen": "Nutzer meldet: Lösungsvorschlag hat nicht geholfen → Service Desk",
    "POST /api/tickets/<id>/entscheidung": "Service Desk: {aktion: uebernehmen|korrigieren|schliessen, weg?, prioritaet?, team?, kommentar?}",
}


# ------------------------------------------------------------------ Hilfen
def _jetzt():
    return datetime.now().isoformat(timespec="seconds")


def _eingangszeit(ctx):
    """Simulierter Tag der Mock-Daten (für bekannte Störungen) mit der aktuellen Uhrzeit."""
    n = datetime.now()
    return ctx.TESTTAG.replace(hour=n.hour, minute=n.minute).isoformat(timespec="minutes")


def status_von(t):
    """Lesbarer Status aus Agent-Ergebnis und Entscheidungen."""
    e = t.get("entscheidung") or {}
    if e.get("aktion") == "schliessen":
        return "Geschlossen"
    if t.get("agent_status") == "in_bewertung":
        return "Agent bewertet …"
    if t.get("agent_status") == "fehler":
        return "Nicht automatisch bewertet – Service Desk"
    if t.get("nicht_geholfen"):
        return "Lösung hat nicht geholfen – Service Desk"
    if e.get("aktion") in ("uebernehmen", "korrigieren"):
        return "Vom Service Desk bestätigt" if e["aktion"] == "uebernehmen" else "Vom Service Desk korrigiert"
    weg = t.get("weg")
    return {
        "Lösungsvorschlag": "Lösung vorgeschlagen",
        "Rückfrage": "Wartet auf Ihre Antwort",
        "Weiterleitung": f"Weitergeleitet an {t.get('team', '')}",
        "Übergabe an Mensch": "Wartet auf Service Desk",
        "Sicherheitseskalation": "Bei Information Security",
        "Keine Triage – Service Request": "Als Service Request weitergegeben",
    }.get(weg, "Eingegangen")


def braucht_menschen(t):
    e = (t.get("entscheidung") or {}).get("aktion")
    if e in ("uebernehmen", "korrigieren", "schliessen"):
        return False
    return t.get("weg") in KRITISCH or t.get("nicht_geholfen") or t.get("agent_status") == "fehler"


def _an_agent(ctx, tid, rueckfrage_antwort=None):
    """Ticket im Hintergrund an den n8n-Agenten schicken."""
    with ctx.LOCK:
        t = dict(ctx.STATE["tickets"][tid])
        ctx.STATE["tickets"][tid]["agent_status"] = "in_bewertung"
        ctx.speichern()

    def lauf():
        daten = {"ticket_id": tid, "eingangszeit": t["eingang"], "kanal": "Portal (Matrix42)", "melder_id": t["melder"],
                 "betreff": t["betreff"], "beschreibung": t["beschreibung"], "modell": MODELL}
        if rueckfrage_antwort:
            daten["rueckfrage_antwort"] = rueckfrage_antwort
        try:
            req = urllib.request.Request(WEBHOOK, data=json.dumps(daten).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=600) as r:
                ergebnis = json.loads(r.read().decode("utf-8") or "{}")
            status, fehler = ("fertig", None) if ergebnis.get("weg") else ("fehler", "Agent lieferte kein Ergebnis")
        except Exception as e:  # noqa: BLE001  (n8n/Ollama nicht erreichbar → Ticket geht nicht verloren)
            status, fehler = "fehler", f"Agent nicht erreichbar: {e}"
        with ctx.LOCK:
            x = ctx.STATE["tickets"][tid]
            x["agent_status"], x["agent_fehler"] = status, fehler
            if status == "fertig" and x.get("nachricht_an_nutzer"):
                x.setdefault("nachrichten", []).append({"von": "Agent", "zeit": _jetzt(), "text": x["nachricht_an_nutzer"],
                                                        "art": x.get("weg")})
            elif status == "fertig":  # Statusnachricht, wenn der Agent selbst nichts an den Nutzer schreibt
                text = {
                    "Weiterleitung": f"Ihr Ticket wurde an das zuständige Team ({x.get('team')}) weitergeleitet.",
                    "Übergabe an Mensch": "Ihr Ticket wird von einem Mitarbeiter im Service Desk bearbeitet.",
                    "Keine Triage – Service Request": "Ihre Anfrage wurde als Service Request in den Freigabeprozess gegeben.",
                }.get(x.get("weg"))
                if text:
                    x.setdefault("nachrichten", []).append({"von": "System", "zeit": _jetzt(), "text": text})
            elif status == "fehler":
                x.setdefault("nachrichten", []).append({"von": "System", "zeit": _jetzt(),
                                                        "text": "Ihr Ticket ist eingegangen und wird vom Service Desk bearbeitet."})
            ctx.speichern()

    threading.Thread(target=lauf, daemon=True).start()


def _kb_details(ctx, kb_archiv):
    ids = [s.strip() for s in str(kb_archiv or "").split(";") if s.strip()]
    kb = [a for a in ctx.DATEN["kb"] if a["KB-ID"] in ids]
    archiv = [a for a in ctx.DATEN["archiv"] if a["Archiv-ID"] in ids]
    st = [s for s in ctx.DATEN["stoerungen"] if s["ID"] in ids]
    return {"kb": kb, "archiv": archiv, "stoerungen": st}


def _benachrichtigungen(ctx, tid):
    out = []
    if os.path.exists(ctx.LOG_DATEI):
        with open(ctx.LOG_DATEI, encoding="utf-8") as f:
            for zeile in f:
                zeit, _, js = zeile.partition(" | ")
                try:
                    d = json.loads(js)
                except ValueError:
                    continue
                if d.get("ticket_id") == tid:
                    out.append({"zeit": zeit, **d})
    return out


def _liste(ctx):
    with ctx.LOCK:
        return [dict(t) for t in ctx.STATE["tickets"].values()]


def _anreichern(t):
    t = dict(t)
    t["status"] = status_von(t)
    t["braucht_menschen"] = bool(braucht_menschen(t))
    return t


# ------------------------------------------------------------------ HTTP
def _html(handler, datei, typ="text/html; charset=utf-8"):
    pfad = os.path.join(WEB, datei)
    with open(pfad, "rb") as f:
        body = f.read()
    handler.send_response(200)
    handler.send_header("Content-Type", typ)
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)
    return True


def get(handler, ctx, teile, q):
    """True, wenn die Anfrage hier beantwortet wurde."""
    if teile in ([], ["index.html"]):
        return _html(handler, "start.html")
    if teile == ["portal"]:
        return _html(handler, "portal.html")
    if teile == ["servicedesk"]:
        return _html(handler, "servicedesk.html")
    if teile == ["stil.css"]:
        return _html(handler, "stil.css", "text/css; charset=utf-8")
    if teile[:1] != ["api"]:
        return False
    a = handler._antwort
    if teile == ["api"]:
        a(200, {"endpunkte": API_DOKU})
    elif teile == ["api", "nutzer"]:
        a(200, {"nutzer": [{"id": k, "name": f"{v['Vorname']} {v['Nachname']}", "abteilung": v["Abteilung"],
                            "standort": v["Standort / Etage"], "geraet": v["Gerätetyp"]} for k, v in ctx.DATEN["cmdb"].items()]})
    elif teile == ["api", "stammdaten"]:
        teams = sorted({z["Zuständiges Team / Queue"] for z in ctx.DATEN["zustaendigkeiten"]})
        a(200, {"wege": ["Lösungsvorschlag", "Rückfrage", "Weiterleitung", "Übergabe an Mensch", "Sicherheitseskalation",
                         "Keine Triage – Service Request"], "prioritaeten": ["P1", "P2", "P3", "P4", "–"], "teams": teams})
    elif teile == ["api", "tickets"]:
        ts = [_anreichern(t) for t in _liste(ctx)]
        if q.get("melder"):  # Portal-Sicht: nur im Portal erstellte Tickets dieses Melders
            ts = [t for t in ts if t.get("melder") == q["melder"] and t.get("quelle") == "portal"]
        queue = q.get("queue")
        if queue == "mensch":
            ts = [t for t in ts if t["braucht_menschen"]]
        elif queue == "automatisch":
            ts = [t for t in ts if not t["braucht_menschen"] and t["status"] != "Geschlossen"]
        elif queue == "erledigt":
            ts = [t for t in ts if (t.get("entscheidung") or {}).get("aktion")]
        ts.sort(key=lambda t: t.get("angelegt") or t.get("bearbeitet_um") or "", reverse=True)
        felder = ("ticket_id", "eingang", "angelegt", "melder", "betreff", "weg", "prioritaet", "team", "konfidenz",
                  "status", "braucht_menschen", "agent_status", "quelle", "entscheidung")
        a(200, {"tickets": [{k: t.get(k) for k in felder} for t in ts]})
    elif teile == ["api", "kennzahlen"]:
        ts = [_anreichern(t) for t in _liste(ctx)]
        bewertet = [t for t in ts if t.get("weg")]
        entsch = [t for t in ts if (t.get("entscheidung") or {}).get("aktion") in ("uebernehmen", "korrigieren")]
        korr = [t for t in entsch if t["entscheidung"]["aktion"] == "korrigieren"]
        dauer = [float(t["dauer_s"]) for t in bewertet if t.get("dauer_s")]
        a(200, {"tickets": len(ts), "vom_agent_bewertet": len(bewertet), "braucht_menschen": sum(t["braucht_menschen"] for t in ts),
                "automatisch": sum(1 for t in bewertet if t.get("weg") not in KRITISCH),
                "gepruefte_vorschlaege": len(entsch), "korrigiert": len(korr),
                "korrekturquote": round(len(korr) / len(entsch) * 100) if entsch else None,
                "sekunden_pro_ticket": round(sum(dauer) / len(dauer), 1) if dauer else None})
    elif len(teile) == 3 and teile[1] == "tickets":
        with ctx.LOCK:
            t = ctx.STATE["tickets"].get(teile[2])
        if not t:
            a(404, {"fehler": "Ticket unbekannt"})
        else:
            t = _anreichern(t)
            t["details"] = _kb_details(ctx, t.get("kb_archiv"))
            t["benachrichtigungen"] = _benachrichtigungen(ctx, teile[2])
            nutzer = ctx.DATEN["cmdb"].get(t.get("melder"))
            t["melder_name"] = f"{nutzer['Vorname']} {nutzer['Nachname']}" if nutzer else "unbekannt"
            a(200, t)
    else:
        a(404, {"fehler": "unbekannter API-Pfad", "siehe": "/api"})
    return True


def post(handler, ctx, teile, body):
    if teile[:1] != ["api"]:
        return False
    a = handler._antwort
    if teile == ["api", "tickets"]:
        betreff, text, melder = (body.get("betreff") or "").strip(), (body.get("beschreibung") or "").strip(), body.get("melder_id")
        if not (betreff and text and melder):
            a(400, {"fehler": "Melder, Betreff und Beschreibung sind Pflicht"})
            return True
        with ctx.LOCK:
            nr = 1 + sum(1 for k in ctx.STATE["tickets"] if k.startswith("INC-"))
            tid = f"INC-{nr:04d}"
            while tid in ctx.STATE["tickets"]:
                nr += 1
                tid = f"INC-{nr:04d}"
            ctx.STATE["tickets"][tid] = {
                "ticket_id": tid, "quelle": "portal", "angelegt": _jetzt(), "eingang": _eingangszeit(ctx), "melder": melder,
                "betreff": betreff, "beschreibung": text, "nachrichten": [{"von": "Nutzer", "zeit": _jetzt(), "text": text}],
                "verlauf": [],
            }
            ctx.speichern()
        _an_agent(ctx, tid)
        a(201, {"ticket_id": tid})
        return True

    if len(teile) == 4 and teile[1] == "tickets":
        tid, aktion = teile[2], teile[3]
        with ctx.LOCK:
            t = ctx.STATE["tickets"].get(tid)
            if not t:
                a(404, {"fehler": "Ticket unbekannt"})
                return True
            if aktion == "antwort":
                text = (body.get("text") or "").strip()
                if not text:
                    a(400, {"fehler": "Text fehlt"})
                    return True
                t.setdefault("nachrichten", []).append({"von": "Nutzer", "zeit": _jetzt(), "text": text})
                ctx.speichern()
            elif aktion == "nicht-geholfen":
                t["nicht_geholfen"] = True
                t.setdefault("nachrichten", []).append({"von": "Nutzer", "zeit": _jetzt(), "text": "Die vorgeschlagene Lösung hat nicht geholfen."})
                t["nachrichten"].append({"von": "System", "zeit": _jetzt(),
                                         "text": "Ihr Ticket wurde an einen Mitarbeiter im Service Desk übergeben."})
                ctx.speichern()
            elif aktion == "entscheidung":
                e = {"aktion": body.get("aktion"), "zeit": _jetzt(), "kommentar": body.get("kommentar") or ""}
                if e["aktion"] not in ("uebernehmen", "korrigieren", "schliessen"):
                    a(400, {"fehler": "aktion muss uebernehmen, korrigieren oder schliessen sein"})
                    return True
                if e["aktion"] == "korrigieren":
                    e["vorher"] = {k: t.get(k) for k in ("weg", "prioritaet", "team")}
                    for k in ("weg", "prioritaet", "team"):
                        if body.get(k):
                            e[k] = body[k]
                            t[k] = body[k]
                t["entscheidung"] = e
                if e["kommentar"]:
                    t.setdefault("nachrichten", []).append({"von": "Service Desk", "zeit": _jetzt(), "text": e["kommentar"]})
                ctx.speichern()
            else:
                a(404, {"fehler": "unbekannte Aktion"})
                return True
        if aktion == "antwort":
            _an_agent(ctx, tid, rueckfrage_antwort=body["text"].strip())
        a(200, {"ok": True, "ticket_id": tid})
        return True
    a(404, {"fehler": "unbekannter API-Pfad", "siehe": "/api"})
    return True
