"""Baut den n8n-Workflow (Incident-Triage-Agent) aus den JS-Dateien in ./code.
Ergebnis: incident_triage_agent.json  -> in n8n importieren (Menü "Import from File" oder CLI).
"""
import json
import os
import uuid

HIER = os.path.dirname(os.path.abspath(__file__))
MOCK = "http://127.0.0.1:8765"
OLLAMA = "http://127.0.0.1:11434"


def code(datei):
    with open(os.path.join(HIER, "code", datei), encoding="utf-8") as f:
        return f.read()


nodes, conns = [], {}


def node(name, typ, version, params, pos, **extra):
    n = {"parameters": params, "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "name": name,
         "type": typ, "typeVersion": version, "position": pos, **extra}
    nodes.append(n)
    return name


def verbinde(von, nach, ausgang=0):
    lst = conns.setdefault(von, {"main": []})["main"]
    while len(lst) <= ausgang:
        lst.append([])
    lst[ausgang].append({"node": nach, "type": "main", "index": 0})


def code_node(name, datei, pos):
    return node(name, "n8n-nodes-base.code", 2, {"jsCode": code(datei)}, pos)


def http_get(name, url, pos, voll=False):
    opts = {"timeout": 10000}
    if voll:
        opts["response"] = {"response": {"fullResponse": True, "neverError": True}}
    return node(name, "n8n-nodes-base.httpRequest", 4.2, {"url": url, "options": opts}, pos,
                onError="continueRegularOutput")


def http_post(name, url, body_expr, pos, timeout=300000):
    return node(name, "n8n-nodes-base.httpRequest", 4.2, {
        "method": "POST", "url": url, "sendBody": True, "specifyBody": "json",
        "jsonBody": body_expr, "options": {"timeout": timeout}}, pos, onError="continueRegularOutput")


def if_node(name, expr, pos):
    return node(name, "n8n-nodes-base.if", 2.2, {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
            "conditions": [{"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name + "c")), "leftValue": expr,
                            "rightValue": "", "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
            "combinator": "and"},
        "options": {}}, pos)


X = 240  # Rasterabstand
wh = node("Neues Ticket (Webhook)", "n8n-nodes-base.webhook", 2,
          {"httpMethod": "POST", "path": "triage", "responseMode": "responseNode", "options": {}},
          [0, 300], webhookId="5d1c3f0e-triage-agent-0000-000000000001")
a = code_node("Ticket übernehmen", "01_ticket_uebernehmen.js", [X, 300])
b = http_get("CMDB: Nutzer & Gerät", f"={MOCK}/cmdb/{{{{ $json.ticket.melder }}}}", [2 * X, 300], voll=True)
c = http_get("Zuständigkeiten laden", f"{MOCK}/zustaendigkeiten", [3 * X, 300])
d = code_node("Vorbereitung & Sicherheitscheck (Regel)", "02_vorbereitung_sicherheit.js", [4 * X, 300])
e = if_node("Sicherheitsverdacht (Regel)?", "={{ $json.sicherheit_regel }}", [5 * X, 300])
f = code_node("LLM-Prompt bauen (Klassifizierung)", "03_llm_prompt_klassifizierung.js", [6 * X, 400])
g = http_post("LLM: Ticket verstehen & einordnen", f"{OLLAMA}/api/chat",
              "={{ JSON.stringify($json.ollama_body) }}", [7 * X, 400])
h = code_node("LLM-Antwort prüfen (Plausibilität)", "04_llm_antwort_pruefen.js", [8 * X, 400])
i = if_node("Sicherheitsverdacht (LLM)?", "={{ $json.sicherheit_llm }}", [9 * X, 400])
j = http_get("Kontext laden (KB, Archiv, Störungen, Tickets)",
             f"={MOCK}/kontext?service={{{{ encodeURIComponent($json.llm1.service) }}}}", [10 * X, 500])
k = code_node("Kandidaten vorfiltern & Häufung zählen", "05_kandidaten_haeufung.js", [11 * X, 500])
l = http_post("LLM: Lösung & bekannte Störung bewerten", f"{OLLAMA}/api/chat",
              "={{ JSON.stringify($json.ollama_body) }}", [12 * X, 500])
m = code_node("Entscheidungslogik (Regeln)", "06_entscheidungslogik.js", [13 * X, 500])
s = code_node("Sicherheitseskalation", "07_sicherheitseskalation.js", [10 * X, 100])
erg = node("Ergebnis", "n8n-nodes-base.code", 2, {"jsCode": "// Zusammenführung beider Pfade\nreturn $input.all();"}, [14 * X, 300])
up = http_post("Matrix42: Ticket aktualisieren (simuliert)",
               f"={MOCK}/tickets/{{{{ $json.ergebnis.ticket_id }}}}", "={{ JSON.stringify($json.ergebnis) }}",
               [15 * X, 300], timeout=10000)
n_if = if_node("Mensch benachrichtigen?", "={{ !!$('Ergebnis').first().json.benachrichtigung }}", [16 * X, 300])
notify = http_post("Benachrichtigung Service Desk (Test-Kanal)", f"{MOCK}/notify",
                   "={{ JSON.stringify($('Ergebnis').first().json.benachrichtigung) }}", [17 * X, 200], timeout=10000)
resp = node("Antwort", "n8n-nodes-base.respondToWebhook", 1.1, {
    "respondWith": "json", "responseBody": "={{ JSON.stringify($('Ergebnis').first().json.ergebnis) }}", "options": {}},
    [18 * X, 300], onError="continueRegularOutput")

# Zweiter Startpunkt für den Editor: Klick auf "Execute workflow" -> Beispielticket läuft durch
man = node("Testticket (manuell)", "n8n-nodes-base.manualTrigger", 1, {}, [-2 * X, 560])
beispiel = node("Beispielticket", "n8n-nodes-base.code", 2, {"jsCode": """// Beispielticket zum Ausprobieren im Editor – Text gern ändern und erneut ausführen.
// Melder-IDs U-001 bis U-025 existieren in der Mock-CMDB.
const jetzt = new Date();
const eingang = `2026-12-07T${String(jetzt.getHours()).padStart(2, '0')}:${String(jetzt.getMinutes()).padStart(2, '0')}`;
return [{ json: { body: {
  ticket_id: 'DEMO-' + jetzt.getTime().toString().slice(-5),
  eingangszeit: eingang,
  kanal: 'Portal (Matrix42)',
  melder_id: 'U-002',
  betreff: 'Outlook Kennwort',
  beschreibung: 'Outlook fragt dauernd nach dem Kennwort, Mails gehen aber noch.',
  modell: 'gpt-oss:20b',
} } }];"""}, [-X, 560])

# Dritter Startpunkt: ALLE Testtickets aus der Mock-Excel durch den Agenten schicken + Ergebnis-Excel erzeugen
Y = 820
alle = node("Alle Testtickets aus Excel (manuell)", "n8n-nodes-base.manualTrigger", 1, {}, [-2 * X, Y])
reset = http_post("Ticketsystem zurücksetzen", f"{MOCK}/admin/reset", "{}", [-X, Y], timeout=10000)
laden = http_get("Testtickets aus Excel laden", f"{MOCK}/testtickets", [0, Y])
split = node("Einzelne Tickets", "n8n-nodes-base.code", 2, {"jsCode": """// Ein Item pro Testticket (Reihenfolge = Eingangszeit, wichtig für die Häufungserkennung)
const modell = 'gpt-oss:20b';
return $json.tickets.map(t => ({ json: { ...t, modell } }));"""}, [X, Y])
schleife = node("Ein Ticket nach dem anderen", "n8n-nodes-base.splitInBatches", 3, {"batchSize": 1, "options": {}},
                [2 * X, Y])
senden = node("Ticket an Agent senden (Webhook)", "n8n-nodes-base.httpRequest", 4.2, {
    "method": "POST", "url": "http://127.0.0.1:5678/webhook/triage", "sendBody": True, "specifyBody": "json",
    "jsonBody": "={{ JSON.stringify($json) }}", "options": {"timeout": 600000}},
    [3 * X, Y + 160], onError="continueRegularOutput")
sammeln = node("Ergebnisse sammeln", "n8n-nodes-base.code", 2, {"jsCode": """// Kurzübersicht aller Agent-Entscheidungen
const zeilen = $input.all().map(i => i.json);
return [{ json: { bearbeitet: zeilen.length, uebersicht: zeilen.map(z => `${z.ticket_id}: ${z.weg} | ${z.prioritaet} | ${z.team}`) } }];"""},
    [3 * X, Y - 100])
export = http_post("Ergebnis-Excel erzeugen (Auswertung)", f"{MOCK}/admin/export",
                   "={{ JSON.stringify({ quelle: 'n8n', modell: 'gpt-oss:20b' }) }}", [4 * X, Y - 100], timeout=60000)

for von, nach in [(alle, reset), (reset, laden), (laden, split), (split, schleife), (senden, schleife), (sammeln, export)]:
    verbinde(von, nach)
verbinde(schleife, sammeln, 0)   # Ausgang "done": alle Tickets bearbeitet
verbinde(schleife, senden, 1)    # Ausgang "loop": nächstes Ticket

for von, nach in [(man, beispiel), (beispiel, a), (wh, a), (a, b), (b, c), (c, d), (d, e), (f, g), (g, h), (h, i), (j, k), (k, l), (l, m),
                  (m, erg), (s, erg), (erg, up), (up, n_if), (notify, resp)]:
    verbinde(von, nach)
verbinde(e, s, 0); verbinde(e, f, 1)
verbinde(i, s, 0); verbinde(i, j, 1)
verbinde(n_if, notify, 0); verbinde(n_if, resp, 1)

# Excel-Startpunkt zuerst, damit "Execute workflow" bzw. "n8n execute" ihn standardmäßig nimmt
nodes.sort(key=lambda n: 0 if n["name"] == alle else 1)

workflow = {
    "id": "iIRXbE0mEqWls0M1",
    "name": "Incident-Triage-Agent",
    "nodes": nodes,
    "connections": conns,
    "settings": {"executionOrder": "v1"},
    "active": False,
    "pinData": {},
}
ziel = os.path.join(HIER, "incident_triage_agent.json")
with open(ziel, "w", encoding="utf-8") as fh:
    json.dump(workflow, fh, ensure_ascii=False, indent=2)
print("geschrieben:", ziel, "-", len(nodes), "Knoten")
