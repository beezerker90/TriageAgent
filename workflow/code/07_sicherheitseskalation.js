// Sicherheitseskalation: normaler Ablauf stoppt sofort, Übergabe an Information Security.
// Wird entweder von der festen Regel oder vom LLM (umschriebene Fälle) ausgelöst.
const d = $json;
const k = d.llm1 || null;     // nur vorhanden, wenn der LLM-Schritt schon gelaufen ist
const ausloeser = d.sicherheit_regel
  ? `Regel (Muster: ${d.sicherheit_treffer.join(', ')})`
  : 'LLM-Bewertung (umschriebener Sicherheitsfall)';

const ergebnis = {
  ticket_id: d.ticket.id,
  eingang: d.ticket.eingang,
  melder: d.ticket.melder,
  betreff: d.ticket.betreff,
  ticketart: 'Sicherheitsvorfall',
  kategorie: k ? k.kategorie : 'Sicherheitsverdacht (Regel)',
  service: 'Information Security',
  auswirkung: k ? k.auswirkung : '',
  dringlichkeit: k ? k.dringlichkeit : '',
  prioritaet: '–',
  weg: 'Sicherheitseskalation',
  team: 'Information Security',
  kb_archiv: '',
  konfidenz: k ? k.konfidenz : 100,
  zusammenfassung: k ? k.zusammenfassung : `${d.ticket.betreff}: ${d.ticket.beschreibung}`,
  begruendung: `${k ? k.begruendung + ' | ' : ''}Regel: Sicherheitsverdacht durch ${ausloeser} → Ablauf gestoppt, sofort an Information Security`,
  regelpfad: [`Sicherheitsverdacht: ${ausloeser}`, 'Ablauf gestoppt → Information Security'],
  hinweise: ['Keine weiteren automatischen Schritte'],
  nachricht_an_nutzer: 'Ihre Meldung wurde an das Information-Security-Team weitergegeben. Bitte trennen Sie Ihr Gerät vom Netzwerk und warten Sie auf Rückmeldung.',
  cmdb: d.cmdb ? { abteilung: d.cmdb['Abteilung'], standort: d.cmdb['Standort / Etage'], geraet: `${d.cmdb['Gerätetyp']} ${d.cmdb['Gerätename'] || ''}`.trim() } : d.cmdb_status,
  modell: k ? d.modell : '(nur Regel)',
  dauer_s: +((Date.now() - d.start_ms) / 1000).toFixed(1),
  bearbeitet_um: new Date().toISOString(),
};
const benachrichtigung = {
  an: 'Information Security', betreff: `Sicherheitsverdacht: ${d.ticket.id} ${d.ticket.betreff}`,
  ticket_id: d.ticket.id, weg: ergebnis.weg, team: ergebnis.team, prioritaet: '–', begruendung: ergebnis.begruendung,
};
return [{ json: { ergebnis, benachrichtigung } }];
