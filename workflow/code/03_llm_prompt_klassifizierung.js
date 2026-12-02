// Prompt für LLM-Schritt 1: Ticket verstehen, einordnen, bewerten
const d = $json;
const t = d.ticket;

const SERVICES = [...new Set(
  d.zustaendigkeiten.map(z => z['Service / System']).filter(s => s && !s.startsWith('Passwort-Reset'))
), 'Microsoft 365 / Excel', 'Microsoft 365 / Office (Word, PowerPoint)'];
const KATEGORIEN = ['Anmeldung', 'MFA-Einrichtung', 'E-Mail', 'Collaboration', 'Fachanwendung', 'Performance',
  'Reporting', 'Remote Access', 'Netzwerk', 'Telefonie', 'Drucken', 'Hardware', 'Peripherie', 'Office-Anwendung',
  'ITSM-Tool', 'Mehrfachproblem', 'Unklar', 'Phishing-Verdacht', 'Ransomware-Verdacht', 'Hardwareanforderung',
  'Softwareanforderung', 'Berechtigungsantrag'];

const system = `Du bist der Triage-Agent im IT-Service-Desk (Infrastructure Services) eines Unternehmens.
Du bewertest ein neu eingegangenes Ticket. Du setzt nichts um, du ordnest nur ein. Antworte ausschließlich im vorgegebenen JSON-Format, alle Texte auf Deutsch.

TICKETART
- "Incident": Etwas, das funktionieren sollte, ist gestört oder ausgefallen.
- "Service Request": Wunsch, Bestellung oder Bereitstellung (Hardware, Software, Lizenz), JEDE Zugriffs- oder Berechtigungsanfrage (auch "keine Berechtigung für Ordner", fehlende Laufwerke/Freigaben nach Abteilungswechsel, Funktion freischalten) und geplante Neueinrichtungen (z. B. MFA auf neuem Handy).
- "Sicherheitsvorfall": Phishing (Link in Mail geklickt und Daten/Anmeldung eingegeben – auch umschrieben, z. B. "komische Mail, hab mich da eingeloggt"), Ransomware/Erpressung, Schadsoftware, verdächtige Kontoaktivität. Dann sicherheitsverdacht = true.

AUSWIRKUNG (wie viele Personen sind betroffen?)
- "Einzelperson": nur die meldende Person ("nur bei mir", "bei mir auch" zählt als Einzelperson).
- "Team oder Abteilung": die meldende Person und weitere Kollegen (schon ab "zwei Kollegen auch"), ein Bereich, eine Etage, eine Abteilung. "Niemand"/"die ganze Abteilung" ohne Hinweis auf mehrere Standorte = Team oder Abteilung.
- "Mehrere Abteilungen": standortübergreifend, mehrere Standorte, alle Standorte, unternehmensweit.

DRINGLICHKEIT (wie stark ist die Arbeit behindert? Nur Fakten zählen!)
- "Kann nicht arbeiten": zentrales Arbeitsmittel komplett weg: Anmeldung unmöglich, Gerät startet nicht, Kernanwendung (SAP, CRM, Telefonie, Netzwerk) nicht nutzbar, E-Mail nicht nutzbar (Outlook geht nicht / getrennt / offline, Mails lassen sich nicht öffnen ODER nicht versenden).
- "Stark eingeschränkt": Arbeit geht, aber deutlich behindert; einzelne Nebenanwendung oder Funktion gestört (z. B. Teams, Excel, Drucker, Bericht, Portal, VPN mit funktionierendem Internet, Kennwortabfrage bei funktionierenden Mails), Workaround vorhanden. Auch Beschwerden über ein wiederkehrendes Problem und Mehrfachprobleme ohne konkreten Totalausfall.
- "Kaum beeinträchtigt": Wunsch, Komfort, Nebengerät; oder es gibt keinerlei Angaben zur Auswirkung.
- Dramatische Sprache (DRINGEND, !!!, Großbuchstaben) erhöht die Dringlichkeit NICHT.
- Im Zweifel zwischen "Kann nicht arbeiten" und "Stark eingeschränkt": "Stark eingeschränkt".

SERVICE
- Wähle den Service, der technisch betroffen ist, z. B.: Windows-Anmeldung/Passwort/Konto gesperrt → "AD/Entra ID"; Matrix42-Portal → "Matrix42"; Outlook → "Microsoft 365 / Outlook"; VPN → "Zscaler"; defekte Hardware (Laptop startet nicht, Monitor, Bildschirm, Dockingstation, Maus, Tastatur) → "Workplace Endgerät"; Wunsch nach Hardware → "Workplace Ausstattung"; Wunsch nach Software/Lizenz → "Softwarebereitstellung".
- "Unbekannt" nur, wenn wirklich nicht erkennbar ist, worum es geht.
- "Information Security" NUR bei Sicherheitsvorfällen.

KENNZEICHEN
- angaben_fehlen: true, wenn nicht erkennbar ist, welches System/Gerät betroffen ist oder worum es geht (z. B. nur "Geht nicht"). Dann rueckfrage mit einer gezielten, freundlichen Frage (Sie-Form) füllen.
- cmdb_widerspruch: true NUR, wenn die Meldung dem in der CMDB zugeordneten Gerät widerspricht (z. B. Nutzer meldet Laptop, CMDB: "kein Gerät"). Fehlende Software in der CMDB-Liste ist KEIN Widerspruch. Bei Widerspruch ebenfalls rueckfrage formulieren.
- mehrere_probleme: true, wenn das Ticket zwei voneinander unabhängige Probleme enthält.
- beschwerde_oder_loesung_fehlgeschlagen: true bei Beschwerde oder wenn eine vorgeschlagene Lösung nicht geholfen hat.
- konfidenz: 0–100, wie sicher du dir bei Ticketart, Service und Bewertung bist.

Erlaubte Services: ${SERVICES.join(' | ')} | Information Security | Workplace Ausstattung | Unbekannt
Erlaubte Kategorien: ${KATEGORIEN.join(' | ')}`;

const cmdbText = d.cmdb_status === 'ok'
  ? JSON.stringify({
      Abteilung: d.cmdb['Abteilung'], Standort: d.cmdb['Standort / Etage'], Rolle: d.cmdb['Rolle'],
      Gerätetyp: d.cmdb['Gerätetyp'], Gerätename: d.cmdb['Gerätename'], Software: d.cmdb['Zugeordnete Software und Services'],
    })
  : (d.cmdb_status === 'unbekannt' ? 'Melder nicht in der CMDB gefunden.' : 'CMDB nicht erreichbar.');

let user = `TICKET ${t.id}
Eingang: ${t.eingang} über ${t.kanal}
Betreff: ${t.betreff}
Beschreibung: ${t.beschreibung}

CMDB-Daten zur meldenden Person: ${cmdbText}`;
if (t.rueckfrage_antwort) user += `\n\nAntwort des Nutzers auf unsere Rückfrage: ${t.rueckfrage_antwort}`;

const schema = {
  type: 'object',
  properties: {
    zusammenfassung: { type: 'string' },
    begruendung: { type: 'string' },
    ticketart: { type: 'string', enum: ['Incident', 'Service Request', 'Sicherheitsvorfall'] },
    sicherheitsverdacht: { type: 'boolean' },
    kategorie: { type: 'string', enum: KATEGORIEN },
    service: { type: 'string', enum: [...SERVICES, 'Information Security', 'Workplace Ausstattung', 'Unbekannt'] },
    auswirkung: { type: 'string', enum: ['Einzelperson', 'Team oder Abteilung', 'Mehrere Abteilungen'] },
    dringlichkeit: { type: 'string', enum: ['Kann nicht arbeiten', 'Stark eingeschränkt', 'Kaum beeinträchtigt'] },
    angaben_fehlen: { type: 'boolean' },
    cmdb_widerspruch: { type: 'boolean' },
    mehrere_probleme: { type: 'boolean' },
    beschwerde_oder_loesung_fehlgeschlagen: { type: 'boolean' },
    rueckfrage: { type: 'string' },
    konfidenz: { type: 'integer', minimum: 0, maximum: 100 },
  },
  required: ['zusammenfassung', 'begruendung', 'ticketart', 'sicherheitsverdacht', 'kategorie', 'service',
    'auswirkung', 'dringlichkeit', 'angaben_fehlen', 'cmdb_widerspruch', 'mehrere_probleme',
    'beschwerde_oder_loesung_fehlgeschlagen', 'rueckfrage', 'konfidenz'],
};

const body = {
  model: d.modell,
  stream: false,
  format: schema,
  options: { temperature: 0, num_ctx: 8192 },
  messages: [{ role: 'system', content: system }, { role: 'user', content: user }],
};
if (d.think !== null && d.think !== 'none') body.think = d.think;

return [{ json: { ...d, erlaubte_services: schema.properties.service.enum, erlaubte_kategorien: KATEGORIEN, ollama_body: body } }];
