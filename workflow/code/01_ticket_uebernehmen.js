// Ticket aus dem Webhook übernehmen (simuliert: neues Ticket in Matrix42)
const b = $json.body || {};
return [{
  json: {
    ticket: {
      id: b.ticket_id,
      eingang: b.eingangszeit,               // z. B. "2026-12-07T08:20"
      kanal: b.kanal || 'Portal (Matrix42)',
      melder: b.melder_id,
      betreff: b.betreff || '',
      beschreibung: b.beschreibung || '',
      rueckfrage_antwort: b.rueckfrage_antwort || null,
    },
    modell: b.modell || 'gpt-oss:20b',
    think: b.think ?? 'low',
    start_ms: Date.now(),
  },
}];
