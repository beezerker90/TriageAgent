# Prototyp: Incident-Triage-Agent

Lokaler Prototyp des zentralen Agent-Workflows: **n8n** orchestriert, **Ollama** (gpt-oss:20b) bewertet, eine **Mock-API** simuliert Matrix42, CMDB, Knowledge Base, Archiv und Störungen auf Basis der Mock-Daten-Excel. Projektarbeit KI, FOM Hochschule – alle Daten sind fiktiv.

**Mock-Daten:** Gesucht wird zuerst `..\MockDaten_Incident_Triage_KI_Agent.xlsx` (Arbeitsversion neben dem Repo), sonst die Kopie in `mockdaten\`. Für die Testmatrix-Vorlage `Testmatrix_Coaching3.xlsx` gilt dasselbe. Eine andere Datei lässt sich mit der Umgebungsvariable `MOCKDATEN_EXCEL` setzen.

## Einrichtung auf einem neuen Rechner

Voraussetzungen: Windows, NVIDIA-GPU mit ca. 16 GB VRAM (für gpt-oss:20b), Python 3.11+, ca. 20 GB freier Platz.

1. **Python-Paket:** `pip install -r requirements.txt`
2. **Ollama** (portable ZIP von github.com/ollama/ollama/releases) nach `D:\KI-Tools\ollama` entpacken, dann Modell laden:
   ```bat
   set OLLAMA_MODELS=D:\KI-Tools\ollama-models
   D:\KI-Tools\ollama\ollama.exe serve
   D:\KI-Tools\ollama\ollama.exe pull gpt-oss:20b
   ```
3. **Node.js 24** (portable ZIP) nach `D:\KI-Tools\node`, dann n8n installieren:
   ```bat
   cd /d D:\KI-Tools\n8n && npm init -y && npm install n8n
   ```
4. **Workflow importieren und aktivieren** (mit `N8N_USER_FOLDER=D:\KI-Tools\n8n-data`):
   ```bat
   n8n import:workflow --input=workflow\incident_triage_agent.json
   n8n publish:workflow --id=iIRXbE0mEqWls0M1
   ```
   Alternativ im n8n-Editor über *Import from File*.

Anderer Ort als `D:\KI-Tools`: vor dem Start `set TOOLS=C:\Pfad\zu\den\Tools` ausführen.

## Struktur

| Pfad | Inhalt |
|---|---|
| `workflow/` | n8n-Workflow (`incident_triage_agent.json`), Code der Knoten (`code/*.js`), Build-Skript |
| `mock_systeme.py` | Mock-API (Matrix42, CMDB, KB, Archiv, Störungen) + Web-Oberfläche auf Port 8765 |
| `oberflaeche.py`, `web/` | Portal, Service-Desk-Ansicht und JSON-API |
| `testlauf.py`, `gegenprobe.py` | Testläufe (38 Testtickets bzw. 12 neue Tickets) |
| `auswertung.py`, `testmatrix.py` | Ergebnis-Excel und Testmatrix im Coaching-3-Format |
| `mockdaten/` | Kopie der Mock-Daten und der Testmatrix-Vorlage |
| `ergebnisse/` | finale Ergebnisse für Coaching 3 (Einzelläufe werden nicht versioniert) |
| `daten/` | Laufzeitdaten, nicht versioniert |

## Starten

1. `start_prototyp.bat` doppelklicken. Es öffnen sich drei Fenster: Ollama, Mock-Systeme, n8n.
2. Nach ca. 30 Sekunden <http://localhost:5678> öffnen. Beim ersten Mal ein lokales Owner-Konto anlegen (bleibt nur lokal). Der Workflow **Incident-Triage-Agent** ist schon importiert und aktiv.
3. Im Workflow **„Execute workflow“** klicken. Der Startpunkt **„Alle Testtickets aus Excel (manuell)“** ist voreingestellt:
   - setzt das simulierte Ticketsystem zurück,
   - liest alle Testtickets aus `MockDaten_Incident_Triage_KI_Agent.xlsx`,
   - schickt sie einzeln in Eingangsreihenfolge an den Agenten (ca. 3–4 Minuten),
   - erzeugt die Ergebnis-Excel. Der Pfad steht im letzten Knoten „Ergebnis-Excel erzeugen“.

   Die einzelnen Agent-Durchläufe pro Ticket siehst du danach unter **Executions**.

Ergebnis: `ergebnisse\Testlauf_n8n_<modell>_<zeit>.xlsx`. Sie enthält das Blatt **„Auswertung“** (Kennzahlen, Diagramme, Abweichungen, Übersicht aller Tickets), die ausgefüllten IST-Spalten im Blatt „Tickets“, die Bewertung (grün/gelb/rot) und die Abweichungen in der Spalte „Verbesserung“. Die Original-Excel bleibt unverändert.

Zusätzlich entsteht bei jedem vollständigen Lauf **`ergebnisse\Testmatrix_Coaching3_<zeit>.xlsx`** im Format von `..\Testmatrix_Coaching3.xlsx` (Blätter Übersicht, Testmatrix, Gegenprobe). „Vermutete Ursache“, „Verbesserung“ und „Erkenntnisse“ werden aus `..\Testmatrix_Coaching3.xlsx` übernommen, solange sich das Ergebnis eines Tickets nicht geändert hat. Neue Abweichungen sind als „Zu analysieren“ markiert. Von Hand neu erzeugen: `python testmatrix.py` (neuester Lauf) oder `python testmatrix.py --lauf ergebnisse\<datei>.xlsx`.

**Finales Ergebnis für Coaching 3:** `ergebnisse\ERGEBNIS_Coaching3_Testlauf_final.xlsx` (frühere Zwischenstände liegen in `ergebnisse\alt`).

Weitere Startpunkte:
- **„Testticket (manuell)“ → „Beispielticket“:** ein einzelnes, frei editierbares Ticket zum Vorführen.
- **Kommandozeile** (gleiches Ergebnis, z. B. für Modellvergleiche):

```bat
python testlauf.py                                     :: alle 38 Testtickets mit gpt-oss:20b
python testlauf.py --nur T-003 T-017                   :: einzelne Tickets
python testlauf.py --modell qwen3.5:9b --think false   :: anderes Modell
```

## Web-Oberfläche (Port 8765)

| Adresse | Für wen | Was |
|---|---|---|
| <http://127.0.0.1:8765/portal> | Mitarbeitende | Ticket erstellen (Person aus der CMDB wählen, Beispieltexte per Klick), Antworten des Agenten lesen, Rückfragen beantworten, „Hat nicht geholfen“ melden |
| <http://127.0.0.1:8765/servicedesk> | Service Desk | Warteschlangen (braucht Menschen / alle / automatisch / geprüft), Einschätzung, Begründung und Regelpfad des Agenten, KB-Artikel, Störungen, Kommunikation; Vorschlag übernehmen, korrigieren oder schließen; Kennzahlen inkl. Korrekturquote |
| <http://127.0.0.1:8765/api> | Entwickler | JSON-API, die beide Seiten nutzen |

Ein Portal-Ticket bekommt eine ID `INC-0001 …`, wird im simulierten Matrix42 angelegt und im Hintergrund an den n8n-Webhook geschickt. Als Eingangszeit gilt der simulierte Testtag der Mock-Daten (07.12.2026) mit der aktuellen Uhrzeit, damit bekannte Störungen und Häufungen wie im Test greifen. Ist der Agent nicht erreichbar, landet das Ticket mit dem Vermerk „nicht automatisch bewertet“ beim Service Desk.

Hinweis: Ein Testlauf (`testlauf.py` oder „Alle Testtickets aus Excel“) setzt das simulierte Ticketsystem zurück und löscht damit auch die Portal-Tickets.

Code: `oberflaeche.py` (API) und `web/` (HTML/CSS/JS, ohne externe Bibliotheken).

## Bestandteile

| Datei | Zweck |
|---|---|
| `workflow/incident_triage_agent.json` | n8n-Workflow (20 Knoten), importierbar über *Import from File* |
| `workflow/code/*.js` | Inhalt der Code-Knoten: Regeln, Prompts, Entscheidungslogik (lesbar für die Projektarbeit) |
| `workflow/build_workflow.py` | Baut das Workflow-JSON aus den JS-Dateien neu |
| `mock_systeme.py` | Mock-API auf Port 8765 (liest die Excel) |
| `testlauf.py` | Schickt alle Testtickets an den Agenten und bewertet gegen SOLL |
| `daten/` | Simulierter Ticketstatus in Matrix42 und Benachrichtigungs-Log (Test-Kanal) |

## Ablauf im Workflow

```
Webhook (neues Ticket)
 → Ticket übernehmen → CMDB: Nutzer & Gerät → Zuständigkeiten laden
 → Vorbereitung & Sicherheitscheck (Regel) ──ja──► Sicherheitseskalation ─┐
 → LLM-Prompt bauen → LLM: Ticket verstehen & einordnen                   │
 → LLM-Antwort prüfen (Plausibilität) ──Sicherheit (LLM)──► Sicherheitseskalation
 → Kontext laden (KB, Archiv, Störungen, Tickets)                         │
 → Kandidaten vorfiltern & Häufung zählen   (nur freigegebene KB-Artikel) │
 → LLM: Lösung & bekannte Störung bewerten                                │
 → Entscheidungslogik (Regeln) ───────────────────────────────────────────┤
 → Ergebnis → Matrix42: Ticket aktualisieren → [Benachrichtigung] → Antwort
```

**Das LLM bewertet** Ticketart, Kategorie, Service, Auswirkung, Dringlichkeit, fehlende Angaben, CMDB-Widerspruch, Mehrfachproblem, Beschwerde und Selbsteinschätzung sowie den passenden KB-Artikel, die bekannte Störung und den Lösungstext.

**Die Regeln entscheiden** über Priorität (Matrix), Team (Zuständigkeitstabelle), Sicherheitseskalation, P1/P2 → Mensch, Häufung ≥ 5 in 30 Min. → möglicher Major Incident, höchstens eine Rückfrage, Konfidenz < 80 → Mensch, nur freigegebene Self-Service-Artikel bei Einzelpersonen.

## Fehlerfälle selbst testen

```bash
# CMDB ausfallen lassen / wieder anschalten
curl -X POST 127.0.0.1:8765/admin/cmdb -d "{\"down\": true}"
curl -X POST 127.0.0.1:8765/admin/cmdb -d "{\"down\": false}"

# Antwort auf eine Rückfrage (zweiter Durchlauf desselben Tickets)
python testlauf.py --nur T-003      # danach im n8n-Editor oder per Webhook mit "rueckfrage_antwort" erneut senden
```

## Ändern

- **Regeln/Prompts:** Code-Knoten direkt im n8n-Editor ändern, *oder* `workflow/code/*.js` bearbeiten, `python workflow/build_workflow.py` ausführen und neu importieren.
- **Mock-Daten:** Excel bearbeiten, dann `curl -X POST 127.0.0.1:8765/admin/reload`.
