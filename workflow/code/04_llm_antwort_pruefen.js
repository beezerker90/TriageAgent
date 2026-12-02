// LLM-Antwort lesen und auf Plausibilität prüfen.
// Nicht lesbar / unplausibel -> Konfidenz 0 -> später Übergabe an einen Menschen.
const d = $('LLM-Prompt bauen (Klassifizierung)').first().json;
const antwort = $json;
const { ollama_body, ...rest } = d;

const probleme = [];
let k = null;
try {
  if (antwort.error) throw new Error(typeof antwort.error === 'string' ? antwort.error : JSON.stringify(antwort.error));
  k = JSON.parse(antwort.message.content);
} catch (e) {
  probleme.push('LLM-Antwort nicht lesbar: ' + String(e.message || e).slice(0, 200));
}

const ARTEN = ['Incident', 'Service Request', 'Sicherheitsvorfall'];
const AUSW = ['Einzelperson', 'Team oder Abteilung', 'Mehrere Abteilungen'];
const DRING = ['Kann nicht arbeiten', 'Stark eingeschränkt', 'Kaum beeinträchtigt'];

if (k) {
  if (!ARTEN.includes(k.ticketart)) probleme.push(`Ticketart unplausibel: ${k.ticketart}`);
  if (!AUSW.includes(k.auswirkung)) probleme.push(`Auswirkung unplausibel: ${k.auswirkung}`);
  if (!DRING.includes(k.dringlichkeit)) probleme.push(`Dringlichkeit unplausibel: ${k.dringlichkeit}`);
  if (!d.erlaubte_services.includes(k.service)) probleme.push(`Service unbekannt: ${k.service}`);
  if (k.service === 'Information Security' && k.ticketart !== 'Sicherheitsvorfall' && !k.sicherheitsverdacht) {
    probleme.push('Service "Information Security" ohne Sicherheitsvorfall');
  }
  if (typeof k.konfidenz !== 'number') k.konfidenz = 0;
  if (k.ticketart === 'Sicherheitsvorfall') k.sicherheitsverdacht = true;
  if ((k.angaben_fehlen || k.cmdb_widerspruch) && !(k.rueckfrage || '').trim()) {
    k.rueckfrage = 'Können Sie bitte genauer beschreiben, welches Gerät oder welche Anwendung betroffen ist und was genau passiert?';
  }
}

const plausibel = probleme.length === 0;
const llm1 = plausibel ? k : {
  ...(k || {}),
  ticketart: k && ARTEN.includes(k.ticketart) ? k.ticketart : 'Incident',
  service: k && d.erlaubte_services.includes(k.service) ? k.service : 'Unbekannt',
  kategorie: (k && k.kategorie) || 'Unklar',
  auswirkung: k && AUSW.includes(k.auswirkung) ? k.auswirkung : 'Einzelperson',
  dringlichkeit: k && DRING.includes(k.dringlichkeit) ? k.dringlichkeit : 'Kaum beeinträchtigt',
  sicherheitsverdacht: !!(k && k.sicherheitsverdacht),
  konfidenz: 0,
  begruendung: (k && k.begruendung) || 'Keine verwertbare Antwort des Sprachmodells.',
  zusammenfassung: (k && k.zusammenfassung) || '',
};

return [{
  json: {
    ...rest,
    llm1,
    llm1_dauer_s: antwort.total_duration ? +(antwort.total_duration / 1e9).toFixed(1) : null,
    plausibel,
    plausibilitaet_probleme: probleme,
    sicherheit_llm: !!llm1.sicherheitsverdacht,
  },
}];
