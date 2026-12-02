// Vorbereitung + Sicherheitscheck (feste Regel als Absicherung vor dem LLM)
const start = $('Ticket übernehmen').first().json;
const c = $('CMDB: Nutzer & Gerät').first().json;
const zustaendigkeiten = $json.zustaendigkeiten || [];

let cmdb_status = 'nicht_erreichbar';
let cmdb = null;
if (c.statusCode === 200) { cmdb_status = 'ok'; cmdb = c.body; }
else if (c.statusCode === 404) { cmdb_status = 'unbekannt'; }

const text = `${start.ticket.betreff} ${start.ticket.beschreibung}`.toLowerCase();
const MUSTER = [
  /phishing/,
  /link.{0,40}(geklickt|angeklickt|geöffnet)/,
  /(daten|passwort|kennwort|zugangsdaten|pin|tan).{0,30}(eingegeben|eingetragen|preisgegeben)/,
  /ransom|lösegeld|bitcoin|erpress/,
  /dateien.{0,30}verschlüsselt/,
  /trojaner|malware|virus|schadsoftware/,
  /gehackt|kompromittiert/,
];
const treffer = MUSTER.filter(r => r.test(text)).map(r => r.source);

return [{
  json: {
    ...start,
    cmdb_status,
    cmdb,
    zustaendigkeiten,
    sicherheit_regel: treffer.length > 0,
    sicherheit_treffer: treffer,
  },
}];
