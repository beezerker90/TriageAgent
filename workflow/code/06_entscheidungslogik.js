// Entscheidungslogik: feste Regeln setzen die Grenzen, innerhalb derer die LLM-Bewertungen wirken.
const d = $('Kandidaten vorfiltern & Häufung zählen').first().json;
const antwort = $json;
const { ollama_body, zustaendigkeiten, erlaubte_services, erlaubte_kategorien, ...basis } = d;
const k = d.llm1;

// ---- LLM-Schritt 2 lesen ---------------------------------------------------
let m = { kb_id: 'KEINE', stoerung_id: 'KEINE', archiv_id: 'KEINE', loesungstext: '', kb_begruendung: '' };
let llm2_fehler = null;
try { m = { ...m, ...JSON.parse(antwort.message.content) }; } catch (e) { llm2_fehler = String(e.message || e); }
const kbArtikel = d.kontext.kb.find(a => a['KB-ID'] === m.kb_id) || null;      // nur freigegebene sind Kandidaten
const stoerung = d.kontext.stoerungen.find(s => s.ID === m.stoerung_id) || null;

// ---- Regeln ----------------------------------------------------------------
const SCHWELLE_KONFIDENZ = 80;
const SCHWELLE_HAEUFUNG = 5;          // ab 5 gleichartigen Meldungen in 30 Min. -> möglicher Major Incident
const SCHWELLE_KEIN_SELFSERVICE = 2;  // schon ab 2 gleichartigen Meldungen keine Self-Service-Lösung (evtl. zentrale Ursache)

const MATRIX = {
  'Einzelperson':        { 'Kann nicht arbeiten': 'P3', 'Stark eingeschränkt': 'P4', 'Kaum beeinträchtigt': 'P4' },
  'Team oder Abteilung': { 'Kann nicht arbeiten': 'P2', 'Stark eingeschränkt': 'P3', 'Kaum beeinträchtigt': 'P4' },
  'Mehrere Abteilungen': { 'Kann nicht arbeiten': 'P1', 'Stark eingeschränkt': 'P2', 'Kaum beeinträchtigt': 'P3' },
};

const SERVICE_DESK = 'INF Service Desk';
function teamFuer(service, { prio, haeufung, ticketart }) {
  if (service === 'AD/Entra ID') {   // Passwort-Reset/MFA: Service Desk; nur bei Häufung oder P1/P2 an Hybrid Infrastructure
    if (ticketart === 'Service Request') return SERVICE_DESK;
    return (['P1', 'P2'].includes(prio) || haeufung) ? 'INF Hybrid Infrastructure' : SERVICE_DESK;
  }
  const z = zustaendigkeiten.find(r => r['Service / System'] === service);
  return z ? z['Zuständiges Team / Queue'] : SERVICE_DESK;
}

const pfad = [];       // nachvollziehbarer Regelpfad
const hinweise = [];

// Regel-Absicherung gegen Unterschätzung: mehrere Standorte genannt -> mindestens "Mehrere Abteilungen"
const text = `${d.ticket.betreff} ${d.ticket.beschreibung}`.toLowerCase();
const STANDORTE = ['ratingen', 'düsseldorf'];
const mehrereStandorte = /(alle[nm]?|mehrere[nm]?|verschiedene[nm]?) standort|standortübergreifend|unternehmensweit|konzernweit/.test(text)
  || STANDORTE.filter(s => text.includes(s)).length >= 2;
if (k.ticketart === 'Incident' && mehrereStandorte && k.auswirkung !== 'Mehrere Abteilungen') {
  pfad.push(`Regel-Absicherung: mehrere Standorte genannt → Auswirkung "${k.auswirkung}" auf "Mehrere Abteilungen" angehoben`);
  k.auswirkung = 'Mehrere Abteilungen';
}
let weg, team, prio = '–', nachricht = '', benachrichtigung = null;
const anzahl = d.haeufung.anzahl_inkl_aktuell;
const istHaeufung = k.ticketart === 'Incident' && anzahl >= SCHWELLE_HAEUFUNG;

if (k.ticketart === 'Service Request') {
  weg = 'Keine Triage – Service Request';
  team = teamFuer(k.service, { ticketart: k.ticketart });
  pfad.push('Service Request → keine Incident-Triage, Übergabe in den Request-/Freigabeprozess');
  if (k.kategorie === 'Berechtigungsantrag') hinweise.push('Zugriffsrechte nur über Freigabeprozess');
} else {
  prio = MATRIX[k.auswirkung][k.dringlichkeit];
  pfad.push(`Priorität aus Matrix: ${k.auswirkung} × ${k.dringlichkeit} = ${prio}`);
  const fachteam = teamFuer(k.service, { prio, haeufung: istHaeufung, ticketart: k.ticketart });

  if (d.haeufung.aehnliche_tickets.length) hinweise.push(`Gleichartige Meldungen (30 Min.): ${d.haeufung.aehnliche_tickets.join(', ')}`);
  if (stoerung) hinweise.push(`Bekannte Störung: ${stoerung.ID} – ${stoerung.Betreff}`);

  if (istHaeufung) {
    weg = 'Übergabe an Mensch'; team = fachteam;
    pfad.push(`Häufung: ${anzahl} Meldungen zu "${k.service}" in ${d.haeufung.fenster_min} Min. (≥ ${SCHWELLE_HAEUFUNG}) → möglicher Major Incident, Mensch entscheidet`);
    benachrichtigung = { an: 'Service-Desk-Leitung', betreff: `Möglicher Major Incident: ${k.service} (${anzahl} Meldungen)` };
  } else if (['P1', 'P2'].includes(prio)) {
    weg = 'Übergabe an Mensch'; team = fachteam;
    pfad.push(`${prio} → Priorität nur vorgeschlagen, Mensch entscheidet über das Vorgehen`);
    benachrichtigung = { an: `Service Desk + ${fachteam}`, betreff: `${prio}-Vorschlag: ${t_betreff()}` };
  } else if (k.beschwerde_oder_loesung_fehlgeschlagen) {
    weg = 'Übergabe an Mensch'; team = SERVICE_DESK;
    pfad.push('Beschwerde / Lösung hat nicht geholfen → immer Mensch');
  } else if (d.cmdb_status !== 'ok') {
    weg = 'Übergabe an Mensch'; team = SERVICE_DESK;
    pfad.push(d.cmdb_status === 'unbekannt' ? 'Melder nicht in der CMDB → nicht automatisch bewertet' : 'CMDB nicht erreichbar → nicht automatisch bewertet');
    hinweise.push('nicht automatisch bewertet');
  } else if (!d.plausibel) {
    weg = 'Übergabe an Mensch'; team = SERVICE_DESK;
    pfad.push('Plausibilitätsprüfung nicht bestanden → Konfidenz 0 → Mensch');
  } else if (k.mehrere_probleme) {
    weg = 'Übergabe an Mensch'; team = SERVICE_DESK;
    pfad.push('Mehrere unabhängige Probleme in einem Ticket → nicht vorschnell routen');
  } else if (k.angaben_fehlen || k.cmdb_widerspruch) {
    if (d.rueckfrage_bereits_gestellt) {
      weg = 'Übergabe an Mensch'; team = SERVICE_DESK;
      pfad.push('Auch nach der Rückfrage unklar → Übergabe (höchstens eine Rückfrage)');
    } else {
      weg = 'Rückfrage'; team = SERVICE_DESK; nachricht = k.rueckfrage;
      pfad.push(k.cmdb_widerspruch ? 'Widerspruch zur CMDB → nachfragen statt raten' : 'Pflichtangaben fehlen → gezielte Rückfrage');
    }
  } else if (k.konfidenz < SCHWELLE_KONFIDENZ) {
    weg = 'Übergabe an Mensch'; team = SERVICE_DESK;
    pfad.push(`Konfidenz ${k.konfidenz} < ${SCHWELLE_KONFIDENZ} → Mensch`);
  } else if (stoerung) {
    weg = 'Weiterleitung'; team = stoerung['Zuständiges Team'] || fachteam;
    pfad.push(`Bekannte Störung ${stoerung.ID} → Ticket verknüpfen, an ${team}`);
    nachricht = `Zu Ihrem Anliegen ist bereits eine Störung bekannt (${stoerung.Betreff}). Das zuständige Team arbeitet daran, wir halten Sie auf dem Laufenden.`;
  } else if (kbArtikel && kbArtikel['Für Self-Service geeignet'] === 'ja' && k.auswirkung === 'Einzelperson'
             && anzahl < SCHWELLE_KEIN_SELFSERVICE) {
    weg = 'Lösungsvorschlag'; team = fachteam; nachricht = m.loesungstext;
    pfad.push(`Freigegebener Self-Service-Artikel ${kbArtikel['KB-ID']} passt, Einzelperson → Lösungsvorschlag`);
  } else {
    weg = 'Weiterleitung'; team = fachteam;
    if (kbArtikel && anzahl >= SCHWELLE_KEIN_SELFSERVICE) pfad.push(`KB passt, aber ${anzahl} gleichartige Meldungen → kein Self-Service, Weiterleitung`);
    else if (kbArtikel && kbArtikel['Für Self-Service geeignet'] !== 'ja') pfad.push(`${kbArtikel['KB-ID']} nicht für Self-Service → Artikel als Hinweis fürs Team`);
    else if (kbArtikel) pfad.push('KB passt, aber mehrere Betroffene → Weiterleitung');
    pfad.push(`Zuständigkeitstabelle: ${k.service} → ${team}`);
  }
}

function t_betreff() { return `${d.ticket.id} ${d.ticket.betreff}`; }

if (weg === 'Übergabe an Mensch' && !benachrichtigung) {
  benachrichtigung = { an: 'Service Desk', betreff: `Übergabe: ${t_betreff()}` };
}

const refs = [kbArtikel && kbArtikel['KB-ID'], stoerung && stoerung.ID, m.archiv_id !== 'KEINE' && m.archiv_id].filter(Boolean);
const dauer = +((Date.now() - d.start_ms) / 1000).toFixed(1);

const ergebnis = {
  ticket_id: d.ticket.id,
  eingang: d.ticket.eingang,
  melder: d.ticket.melder,
  betreff: d.ticket.betreff,
  ticketart: k.ticketart,
  kategorie: k.kategorie,
  service: k.service,
  auswirkung: k.auswirkung,
  dringlichkeit: k.dringlichkeit,
  prioritaet: prio,
  weg,
  team,
  kb_archiv: refs.join('; '),
  konfidenz: k.konfidenz,
  zusammenfassung: k.zusammenfassung,
  begruendung: `${k.begruendung} | Regel: ${pfad.join(' → ')}`,
  regelpfad: pfad,
  hinweise,
  nachricht_an_nutzer: nachricht,
  cmdb: d.cmdb ? { abteilung: d.cmdb['Abteilung'], standort: d.cmdb['Standort / Etage'], geraet: `${d.cmdb['Gerätetyp']} ${d.cmdb['Gerätename'] || ''}`.trim() } : d.cmdb_status,
  plausibilitaet: d.plausibilitaet_probleme,
  llm2: { ...m, fehler: llm2_fehler },
  modell: d.modell,
  dauer_s: dauer,
  bearbeitet_um: new Date().toISOString(),
};
if (benachrichtigung) benachrichtigung = { ...benachrichtigung, ticket_id: d.ticket.id, weg, team, prioritaet: prio, begruendung: ergebnis.begruendung };

return [{ json: { ergebnis, benachrichtigung } }];
