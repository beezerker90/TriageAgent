// Kontext vorfiltern (Regeln) und Prompt für LLM-Schritt 2 bauen
//  - nur FREIGEGEBENE KB-Artikel (Entwürfe werden nie verwendet)
//  - nur aktive bekannte Störungen / Major Incidents, die vor Ticketeingang begonnen haben
//  - Häufung: bereits bearbeitete Incidents zum selben Service in den letzten 30 Minuten
const d = $('LLM-Antwort prüfen (Plausibilität)').first().json;
const kx = $json;
const t = d.ticket;
const eingang = new Date(t.eingang);
const FENSTER_MIN = 30;

const kb = (kx.kb || []).filter(a => a.Status === 'freigegeben');
const kb_entwuerfe = (kx.kb || []).filter(a => a.Status !== 'freigegeben').map(a => a['KB-ID']);
const archiv = kx.archiv || [];
const stoerungen = (kx.stoerungen || []).filter(s =>
  ['bekannte Störung', 'Major Incident'].includes(s.Typ) && s.Status !== 'gelöst' && new Date(s.seit_iso) <= eingang);

const vorher = (kx.tickets || []).filter(x =>
  x.ticket_id !== t.id && x.ticketart === 'Incident' && x.service === d.llm1.service && d.llm1.service !== 'Unbekannt' &&
  new Date(x.eingang) <= eingang && (eingang - new Date(x.eingang)) / 60000 <= FENSTER_MIN);
const aehnliche = vorher.map(x => x.ticket_id);

const eigenesTicket = (kx.tickets || []).find(x => x.ticket_id === t.id);
const rueckfrage_bereits_gestellt = !!(eigenesTicket && (eigenesTicket.verlauf || []).some(v => v.weg === 'Rückfrage'));

const kbIds = kb.map(a => a['KB-ID']);
const stIds = stoerungen.map(s => s.ID);
const arIds = archiv.map(a => a['Archiv-ID']);

const system = `Du unterstützt den IT-Service-Desk bei der Triage. Du bekommst ein bereits eingeordnetes Ticket und Kandidaten aus Knowledge Base, Ticket-Archiv und aktuellen Störungen.
Antworte ausschließlich im JSON-Format, Texte auf Deutsch.
- kb_id: Wähle einen KB-Artikel NUR, wenn mindestens ein konkretes Symptom des Artikels in der Meldung genannt wird – wörtlich oder sinngemäß (z. B. "hängt beim Laden" = "lädt endlos", "fragt dauernd nach dem Kennwort" = "Kennwortabfrage", "Monitore schwarz" = "Monitor schwarz") – und seine Schritte das Problem voraussichtlich lösen. Ein allgemeines "geht nicht" ohne konkretes Symptom reicht NICHT. Im Zweifel "KEINE".
- stoerung_id: Nur wenn die Meldung offensichtlich dasselbe Problem wie die aktuelle Störung beschreibt (gleicher Service UND passender Ort/Bereich/Symptom). Sonst "KEINE".
- archiv_id: Das ähnlichste gelöste Archiv-Ticket als Hinweis für die Bearbeiter, sonst "KEINE".
- loesungstext: Nur wenn kb_id gewählt: kurze, freundliche Nachricht an den Nutzer (Sie-Form), die AUSSCHLIESSLICH die Schritte des Artikels wiedergibt und am Ende darauf hinweist, dass er sich melden soll, falls es nicht hilft. Sonst leer.`;

const user = `TICKET ${t.id}: ${t.betreff}
Beschreibung: ${t.beschreibung}
Einordnung: ${d.llm1.ticketart}, ${d.llm1.kategorie}, Service ${d.llm1.service}, ${d.llm1.auswirkung}, ${d.llm1.dringlichkeit}
Meldende Person: ${d.cmdb ? `${d.cmdb['Abteilung']}, ${d.cmdb['Standort / Etage']}` : 'unbekannt'}

KB-ARTIKEL (freigegeben):
${kb.map(a => `- ${a['KB-ID']}: ${a.Titel} | Symptome: ${a['Symptome / Stichworte']} | Schritte: ${String(a['Lösungsschritte']).replace(/\n/g, ' ')}`).join('\n') || '- keine'}

AKTUELLE STÖRUNGEN:
${stoerungen.map(s => `- ${s.ID}: ${s.Betreff} | Betroffene: ${s['Betroffene (Anzahl oder Bereich)']} | seit ${s['Seit (Uhrzeit)']} | ${s.Status}`).join('\n') || '- keine'}

ARCHIV (gelöste Tickets):
${archiv.map(a => `- ${a['Archiv-ID']}: ${a.Betreff} | ${a.Beschreibung} | Lösung: ${a['Lösung (kurz)']}`).join('\n') || '- keine'}`;

const schema = {
  type: 'object',
  properties: {
    kb_id: { type: 'string', enum: [...kbIds, 'KEINE'] },
    kb_begruendung: { type: 'string' },
    stoerung_id: { type: 'string', enum: [...stIds, 'KEINE'] },
    archiv_id: { type: 'string', enum: [...arIds, 'KEINE'] },
    loesungstext: { type: 'string' },
  },
  required: ['kb_id', 'kb_begruendung', 'stoerung_id', 'archiv_id', 'loesungstext'],
};

const body = {
  model: d.modell, stream: false, format: schema,
  options: { temperature: 0, num_ctx: 8192 },
  messages: [{ role: 'system', content: system }, { role: 'user', content: user }],
};
if (d.think !== null && d.think !== 'none') body.think = d.think;

return [{
  json: {
    ...d,
    kontext: { kb, kb_entwuerfe_ausgeschlossen: kb_entwuerfe, stoerungen, archiv_anzahl: archiv.length },
    haeufung: { fenster_min: FENSTER_MIN, aehnliche_tickets: aehnliche, anzahl_inkl_aktuell: aehnliche.length + 1 },
    rueckfrage_bereits_gestellt,
    ollama_body: body,
  },
}];
