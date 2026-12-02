"""
Testlauf von der Kommandozeile (Alternative zum Startpunkt "Alle Testtickets aus Excel" in n8n):
schickt alle Testtickets aus der Mock-Excel nacheinander an den n8n-Agenten und erzeugt
eine Ergebnis-Excel (IST-Spalten, Bewertung, Blatt "Auswertung" mit Diagrammen).

  python testlauf.py                         # alle Tickets, gpt-oss:20b
  python testlauf.py --modell qwen3.5:9b --think false
  python testlauf.py --nur T-016 T-017       # einzelne Tickets

Bewertung: Bestanden = Weg, Priorität und Team stimmen · Teilweise = Weg stimmt · Nicht bestanden = Weg falsch
"""
import argparse
import json
import time
import urllib.request

import auswertung

MOCK = "http://127.0.0.1:8765"


def post(url, daten, timeout=600):
    req = urllib.request.Request(url, data=json.dumps(daten).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:5678/webhook/triage")
    ap.add_argument("--modell", default="gpt-oss:20b")
    ap.add_argument("--think", default="low", help="low/medium/high für gpt-oss, true/false für andere, none = weglassen")
    ap.add_argument("--nur", nargs="*", help="nur diese Ticket-IDs")
    args = ap.parse_args()
    think = {"true": True, "false": False}.get(args.think, args.think)

    tickets = [t for t in auswertung.testtickets() if not args.nur or t["ticket_id"] in args.nur]
    post(f"{MOCK}/admin/reset", {})
    print(f"Modell: {args.modell} | Tickets: {len(tickets)} | Webhook: {args.url}\n")

    ergebnisse = {}
    for t in tickets:
        t0 = time.time()
        try:
            ist = post(args.url, {**t, "modell": args.modell, "think": think})
        except Exception as e:  # noqa: BLE001
            ist = {"weg": "FEHLER", "begruendung": str(e)}
        ist.setdefault("dauer_s", round(time.time() - t0, 1))
        ergebnisse[t["ticket_id"]] = ist
        print(f"{t['ticket_id']}  {ist.get('weg', ''):<32} {ist.get('prioritaet', ''):<3} {ist.get('team', ''):<34} "
              f"{time.time() - t0:5.1f}s", flush=True)

    z = auswertung.schreibe_ergebnis(ergebnisse, args.modell, quelle="testlauf")
    z.pop("abweichungen", None)
    if not args.nur:  # Testmatrix im Format Testmatrix_Coaching3.xlsx (nur bei vollständigem Lauf)
        import testmatrix
        z["testmatrix"] = testmatrix.erstelle(lauf=z["excel"])["datei"]
    print("\n" + json.dumps(z, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
