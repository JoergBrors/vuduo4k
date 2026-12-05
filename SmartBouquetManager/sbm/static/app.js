"use strict";
const $ = (id) => document.getElementById(id);
let csrf = "", offset = 0, shown = [], names = {}, state = {revision: 0, items: []};
let serviceRequest = 0, channelRequest = 0;
let selected = new Set(), anchor = 0, dirty = false, plan = null, proposal = null, dragFrom = null;

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  Object.assign(node, attrs || {});
  return node;
}
function say(text, error) {
  $("message").textContent = text;
  $("message").className = error ? "error" : "";
}
async function api(path, body, raw) {
  const options = {headers: {}};
  if (body !== undefined) {
    options.method = "POST";
    options.headers["X-CSRF-Token"] = csrf;
    options.headers["Content-Type"] = raw ? "application/octet-stream" : "application/json";
    options.body = raw ? body : JSON.stringify(body);
  }
  const response = await fetch("/api/v1/" + path, options);
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && path !== "login") showLogin();
    throw new Error(data.message);
  }
  return data;
}
function run(action) {
  return async (event) => {
    if (event && event.type === "submit") event.preventDefault();
    say("");
    try { await action(event); } catch (error) { say(error.message, true); }
  };
}
function showLogin() { $("login").hidden = false; $("app").hidden = true; }

async function start() {
  const session = await api("session");
  if (!session.authenticated) return showLogin();
  csrf = session.csrf;
  $("login").hidden = true;
  $("app").hidden = false;
  $("logout").hidden = !session.password;
  await loadBouquets();
  await openTab("dashboard");
}

const loaders = {
  dashboard: loadStatus,
  services: () => loadServices(true),
  scan: async () => { await loadTargets(); await loadScan(); },
  catalog: async () => { await loadAstra(); await loadChannels(); },
  bouquets: async () => { await loadNames(); renderBouquet(); await loadReceiver(); await loadTemplates(); await loadPlanner(); },
  apply: async () => { await loadBackups(); await loadSnapshots(); },
  assistant: loadSettings,
  system: async () => {},
};
async function openTab(name) {
  for (const section of document.querySelectorAll("section")) section.classList.toggle("active", section.id === name);
  for (const button of $("tabs").children) {
    if (button.dataset.tab === name) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  await loaders[name]();
}

async function loadStatus() {
  const s = await api("status");
  const rows = [
    ["Version", s.version], ["Receiver-Sender (19,2° Ost)", s.services ?? "–"], ["lamedb", s.lamedb_version ?? "–"],
    ["ASTRA-Katalog", s.channels], ["Abgelehnte Importzeilen", s.rejected],
    ["Letzter Import", s.source ? s.source.imported : "noch keiner"],
    ["Abgleich", s.matches ? Object.entries(s.matches).map(([k, v]) => k + ": " + v).join(", ") : "–"],
    ["Bouquet-Entwürfe", s.bouquets],
  ];
  if (s.installed !== s.version) {
    rows.splice(1, 0, ["Achtung", "Installiert ist " + s.installed + ", es läuft noch " + s.version
      + ". Dienst neu starten: /etc/init.d/smartbouquetmanager restart"]);
  }
  if (s.error) rows.push(["Fehler", s.error]);
  if (s.recovered.length) rows.push(["Nach Abbruch zurückgerollt", s.recovered.join(", ")]);
  $("status").replaceChildren(...rows.flatMap(([k, v]) => [el("dt", k), el("dd", String(v))]));
}

const access = (fta) => fta === true ? "frei" : fta === false ? "verschlüsselt" : "unbekannt";

function fillOptions(select, values) {
  const keep = select.value;
  select.replaceChildren(select.options[0], ...values.map((v) => el("option", v, {value: v})));
  select.value = keep;
}
async function loadServices(reset) {
  const request = ++serviceRequest;
  const query = new URLSearchParams({offset: reset ? 0 : offset, limit: 200});
  for (const field of $("filters").elements) {
    if (field.name && field.value) query.append(field.dataset.filter || field.name, field.value);
  }
  const data = await api("services?" + query);
  if (request !== serviceRequest) return; // a newer search superseded this one
  if (reset) { offset = 0; shown = []; $("serviceRows").replaceChildren(); }
  const form = $("filters").elements;
  fillOptions(form.countries, data.options.countries);
  fillOptions(form.languages, data.options.languages);
  fillOptions(form.genre, data.options.genre);
  fillOptions(form.provider, data.options.provider);
  const duplicates = new Set(data.duplicates.flat());
  for (const row of data.items) {
    names[row.ref] = row.name;
    const tr = el("tr");
    const check = el("input", null, {type: "checkbox", value: row.ref});
    check.setAttribute("aria-label", row.name);
    const first = el("td");
    first.append(check);
    const detail = el("button", "Details", {type: "button", onclick: run(() => showDetail(row))});
    const last = el("td");
    last.append(detail);
    tr.append(first, el("td", row.name + (duplicates.has(row.ref) ? " (mehrfach)" : "")), el("td", row.quality || "?"),
      el("td", access(row.fta)), el("td", row.provider), el("td", row.genre), last);
    $("serviceRows").append(tr);
  }
  shown = shown.concat(data.items);
  offset = shown.length;
  const narrowed = ["genre", "provider", "countries", "languages", "categories"]
    .some((n) => [...$("filters").elements].some((f) => (f.dataset.filter || f.name) === n && f.value));
  $("count").textContent = shown.length + " von " + data.total
    + (narrowed ? " – Sender ohne ASTRA-Angabe sind bei diesen Filtern ausgeblendet" : "");
  $("more").hidden = shown.length >= data.total;
  fillTargets();
}
async function showDetail(row) {
  const text = Object.entries(row).map(([k, v]) => k + ": " + JSON.stringify(v)).join("\n");
  const answer = prompt(text.slice(0, 1500) + "\n\nHerkunftsland korrigieren (leer = unverändert, - = Korrektur löschen):", "");
  if (!answer) return;
  const values = answer === "-" ? {} : {countries: answer.split(",").map((v) => v.trim()).filter(Boolean)};
  await api("overrides", {ref: row.ref, values});
  await loadServices(true);
}
function fillTargets() {
  $("target").replaceChildren(...state.items.map((b) => el("option", b.name + " (" + b.kind + ")", {value: b.id})),
    el("option", "+ neues Bouquet", {value: ""}));
}

async function loadBouquets() {
  state = await api("bouquets");
  dirty = false;
  fillCurrent();
}
async function loadNames() {
  const data = await api("services?limit=5000");
  for (const row of data.items) names[row.ref] = row.name;
}
function fillCurrent(id) {
  const keep = id || $("current").value;
  $("current").replaceChildren(...state.items.map((b) => el("option", b.name + " (" + b.kind + ", " + b.refs.length + ")", {value: b.id})));
  if (state.items.some((b) => b.id === keep)) $("current").value = keep;
  fillTargets();
}
const current = () => state.items.find((b) => b.id === $("current").value);
const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => b.toString(16).padStart(2, "0")).join("");
function changed() { dirty = true; fillCurrent(); renderBouquet(); }
function create(kind, name) {
  const bouquet = {id: newId(), name, kind, refs: []};
  state.items.push(bouquet);
  dirty = true;
  fillCurrent(bouquet.id);
  return bouquet;
}
async function save() {
  state = await api("bouquets", {revision: state.revision, items: state.items});
  dirty = false;
  plan = null;
  $("doApply").disabled = true;
  fillCurrent();
  renderBouquet();
  say("Gespeichert (noch nicht auf den Receiver übernommen).");
}
function renderBouquet(focus) {
  const bouquet = current();
  const refs = bouquet ? bouquet.refs : [];
  $("entriesTitle").textContent = "Sender im Bouquet (" + refs.length + ")";
  $("entries").replaceChildren(...refs.map((ref, index) => {
    const li = el("li", (index + 1) + ". " + (names[ref] || "Nicht mehr vorhanden: " + ref), {tabIndex: 0, draggable: true});
    li.setAttribute("role", "option");
    li.setAttribute("aria-selected", String(selected.has(ref)));
    li.onclick = (event) => {
      if (event.shiftKey) {
        selected = new Set(refs.slice(Math.min(anchor, index), Math.max(anchor, index) + 1));
      } else if (event.metaKey || event.ctrlKey || $("multi").checked) {
        if (!selected.delete(ref)) selected.add(ref);
        anchor = index;
      } else {
        selected = new Set([ref]);
        anchor = index;
      }
      renderBouquet(index);
    };
    li.onkeydown = (event) => {
      const step = {ArrowUp: -1, ArrowDown: 1}[event.key];
      if (step && event.altKey) { event.preventDefault(); if (!selected.has(ref)) selected = new Set([ref]); move(step, ref); }
      else if (step) { event.preventDefault(); const next = $("entries").children[index + step]; if (next) next.focus(); }
      else if (event.key === " ") { event.preventDefault(); if (!selected.delete(ref)) selected.add(ref); renderBouquet(index); }
      else if (event.key === "Delete" || event.key === "Backspace") { event.preventDefault(); if (!selected.has(ref)) selected = new Set([ref]); removeSelected(); }
    };
    li.ondragstart = (event) => { dragFrom = ref; event.dataTransfer.setData("text/plain", ref); };
    li.ondragover = (event) => event.preventDefault();
    li.ondrop = (event) => {
      event.preventDefault();
      if (!dragFrom || dragFrom === ref) return;
      const moving = selected.has(dragFrom) ? refs.filter((r) => selected.has(r)) : [dragFrom];
      if (moving.includes(ref)) return;
      const down = refs.indexOf(dragFrom) < index;
      const rest = refs.filter((r) => !moving.includes(r));
      rest.splice(rest.indexOf(ref) + (down ? 1 : 0), 0, ...moving);
      bouquet.refs = rest;
      changed();
    };
    return li;
  }));
  $("dirty").textContent = dirty ? "Ungespeicherte Änderungen" : "";
  if (focus !== undefined && $("entries").children[focus]) $("entries").children[focus].focus();
}
function move(step, focusRef) {
  const bouquet = current();
  if (!bouquet) return;
  const refs = bouquet.refs.slice();
  const order = step < 0 ? refs.map((_, i) => i) : refs.map((_, i) => i).reverse();
  for (const i of order) {
    const j = i + step;
    if (selected.has(refs[i]) && j >= 0 && j < refs.length && !selected.has(refs[j])) [refs[i], refs[j]] = [refs[j], refs[i]];
  }
  bouquet.refs = refs;
  dirty = true;
  renderBouquet(focusRef ? refs.indexOf(focusRef) : undefined);
}
function removeSelected() {
  const bouquet = current();
  if (!bouquet) return;
  bouquet.refs = bouquet.refs.filter((r) => !selected.has(r));
  selected.clear();
  changed();
}

const STATUS = {matched: "gefunden", reviewed: "manuell geprüft", ambiguous: "mehrdeutig", unmatched: "nicht gefunden"};
function statusText(c) {
  if (c.match.status !== "unmatched") return STATUS[c.match.status];
  return c.transponder_known ? "nicht gefunden (Transponder vorhanden)" : "Transponder fehlt in der Senderliste – Suchlauf nötig";
}
async function loadChannels() {
  const query = new URLSearchParams({text: $("channelText").value, status: $("channelStatus").value, limit: 100});
  for (const name of ["quality", "access"]) {
    const boxes = Array.from($("astra").querySelectorAll(`input[name="${name}"]`));
    const checked = boxes.filter((b) => b.checked);
    if (checked.length === boxes.length) continue; // everything ticked: no filter
    for (const box of checked) query.append(name, box.value);
    if (!checked.length) query.append(name, "");
  }
  const request = ++channelRequest;
  const data = await api("channels?" + query);
  if (request !== channelRequest) return;
  $("channelCount").textContent = data.items.length + " von " + data.total + " angezeigt";
  $("uhdInfo").textContent = data.uhd.catalog
    ? "UHD in der ASTRA-Liste: " + data.uhd.catalog + ", davon auf dem Receiver gefunden: " + data.uhd.on_receiver : "";
  $("channelRows").replaceChildren(...data.items.map((c) => {
    const tr = el("tr"), cell = el("td");
    const options = c.match.candidates.concat(c.match.suggestions);
    if (options.length || c.match.status === "reviewed") {
      const select = el("select");
      select.setAttribute("aria-label", "Zuordnung für " + c.name);
      select.append(el("option", "automatisch", {value: ""}),
        ...options.map((r) => el("option", (data.names[r] || r) + " · " + r, {value: r})));
      if (c.match.status === "reviewed") select.value = c.match.reference;
      select.onchange = run(async () => { await api("mappings", {channel_id: c.id, ref: select.value || null}); await loadChannels(); });
      cell.append(select);
    }
    tr.append(el("td", c.name + " " + c.quality), el("td", c.frequency + " " + c.polarization + " " + c.rate),
      el("td", statusText(c)), cell);
    return tr;
  }));
}
const when = (seconds) => seconds ? new Date(seconds * 1000).toLocaleString("de-DE") : "noch nie";
function changeLines(diff) {
  return ["Neu: " + diff.added.length + "  Entfernt: " + diff.removed.length + "  Geändert: " + diff.changed.length,
    ...diff.added.slice(0, 50).map((n) => "+ " + n), ...diff.removed.slice(0, 50).map((n) => "- " + n),
    ...diff.changed.slice(0, 50).map((c) => "~ " + c.name + " (" + c.fields.join(", ") + ")")];
}
async function loadAstra() {
  const a = await api("astra");
  $("astraConsent").checked = a.consent;
  $("astraInterval").value = a.interval;
  $("astraRefresh").disabled = !a.consent || a.running;
  $("astraBadge").textContent = !a.consent ? "Aus" : a.interval === "off" ? "Manuell" : "Automatisch";
  const lines = ["Letzter erfolgreicher Abruf: " + when(a.state.last_success)];
  if (a.next_due) lines.push("Nächster Abruf: " + when(a.next_due));
  if (a.state.error) lines.push("Letzter Fehler: " + a.state.error + " (bisherige Liste bleibt gültig)");
  if (a.source) {
    lines.push("Katalog: " + (a.source.origin === "download" ? "Abruf " + a.source.url : "manueller Import")
      + ", " + a.source.imported + ", SHA256 " + a.source.sha256.slice(0, 16) + "…");
  }
  $("astraInfo").textContent = lines.join("\n");
}
async function saveAstra() {
  await api("settings", {astra_consent: $("astraConsent").checked, astra_interval: $("astraInterval").value});
  await loadAstra();
}
async function refreshAstra() {
  $("astraRefresh").disabled = true;
  say("ASTRA-Liste wird geladen …");
  try {
    const r = await api("astra/refresh", {});
    $("astraChanges").hidden = !r.diff;
    if (r.diff) $("astraChanges").textContent = changeLines(r.diff).join("\n");
    await loadChannels();
    say((r.result === "updated" ? "Aktualisiert: " : "Unverändert: ") + r.channels + " Sender");
  } finally {
    await loadAstra();
  }
}
async function upload(inputId, path) {
  const file = $(inputId).files[0];
  if (!file) throw new Error("Bitte zuerst eine Datei wählen");
  return api(path, file, true);
}
async function importXlsx(commit) {
  const r = await upload("xlsx", "imports/xlsx" + (commit ? "?commit=1" : ""));
  $("importResult").textContent = [
    (commit ? "Importiert" : "Vorschau") + ": " + r.channels + " Sender, " + r.rejected_total + " Zeilen abgelehnt",
    "Neu: " + r.diff.added.length + "  Entfernt: " + r.diff.removed.length + "  Geändert: " + r.diff.changed.length,
    ...r.diff.removed.slice(0, 50).map((n) => "- " + n),
    ...r.diff.changed.slice(0, 50).map((c) => "~ " + c.name + " (" + c.fields.join(", ") + ")"),
    ...r.rejected.slice(0, 20).map((x) => "Zeile " + x.row + " " + x.name + ": " + x.reason),
  ].join("\n");
  $("commitImport").disabled = commit;
  if (commit) { await loadAstra(); await loadChannels(); }
}

async function makePlan() {
  if (dirty) throw new Error("Bitte zuerst die Bouquets speichern");
  plan = await api("plans", {});
  $("diff").textContent = plan.files.length
    ? plan.files.map((f) => f.action.toUpperCase() + " " + f.name + "\n" + f.diff.join("\n")).join("\n\n")
      + "\n\nAufnahme: " + (plan.recording === null ? "unbekannt" : plan.recording ? "läuft" : "keine")
    : "Keine Änderungen.";
  $("doApply").disabled = !plan.files.length;
}
async function loadBackups() {
  const data = await api("backups");
  $("backups").replaceChildren(...data.items.map((b) => {
    const li = el("li", b.id + " · " + b.state + " · " + b.files.map((f) => f.name).join(", ") + " ");
    if (b.state === "applied") li.append(el("button", "Wiederherstellen", {type: "button", onclick: run(async () => {
      if (!confirm("Zustand vor " + b.id + " wiederherstellen?")) return;
      const r = await api("restore", {backup_id: b.id, approved: true, no_recording: $("noRecording").checked});
      await loadBackups();
      say(r.reloaded ? "Wiederhergestellt und neu geladen." : "Wiederhergestellt. Bitte Senderlisten am Receiver neu laden.");
    })}));
    return li;
  }));
}

function fillModels(ids, selected) {
  const all = Array.from(new Set([selected, ...ids].filter(Boolean))).sort();
  const select = $("settings").elements.openai_model;
  select.replaceChildren(el("option", "– bitte wählen –", {value: ""}), ...all.map((id) => el("option", id, {value: id})));
  select.value = selected || "";
}
function showKey(s) {
  $("keyBadge").textContent = s.openai_key_present ? "Schlüssel vorhanden" : "Kein Schlüssel";
  $("keyState").textContent = s.openai_key_from_environment
    ? "Ein Schlüssel aus der Umgebungsvariable OPENAI_API_KEY hat Vorrang."
    : "Gespeichert wird nur im Datenverzeichnis (Rechte 600). Setzen geht nur lokal, per SSH-Tunnel oder über TLS.";
}
async function loadSettings() {
  const s = await api("settings");
  const defaults = {openai_daily_limit: 10, openai_max_output_tokens: 4000, openai_timeout: 60};
  for (const [key, value] of Object.entries(defaults)) $("settings").elements[key].value = s[key] ?? value;
  fillModels([], s.openai_model);
  showKey(s);
}
async function setKey(key) {
  showKey(await api("openai-key", {key}));
  $("apiKey").value = "";
}

const SCAN_STATE = {idle: "bereit", scanning: "sucht", waiting: "wartet", paused: "pausiert", done: "fertig", error: "Fehler im Plugin"};
async function loadTargets() {
  try {
    const data = await api("scan/targets");
    $("scanTarget").replaceChildren(...data.items.map((t) => el("option",
      t.frequency + " " + t.polarization + " " + t.symbol_rate + (t.reason ? " – " + t.reason + " (" + t.missing.length + ")" : ""),
      {value: t.key})));
  } catch (error) {
    say(error.message, true);
  }
}
const picked = new Set();
let newKeys = [];
const serviceKey = (r) => [r.sid, r.tsid, r.onid].join(":");
function updatePick() {
  $("scanTake").disabled = !picked.size;
  $("scanTake").textContent = "Ausgewählte in die lamedb übernehmen" + (picked.size ? " (" + picked.size + ")" : "");
}
function takeoverText(t) {
  if (!t || !("pending" in t)) return "";
  if (t.pending) return "Übernahme wartet auf das Plugin (Aufnahme, Streaming und nahe Timer werden abgewartet).";
  if (t.error) return "Übernahme fehlgeschlagen: " + t.error;
  if (t.reloaded) return "Senderliste nach Wiederherstellung neu geladen.";
  return [t.added.length + " Sender übernommen" + (t.added.length ? ": " + t.added.join(", ") : "")]
    .concat(t.skipped.map((s) => "Ausgelassen: " + s.name + " – " + s.reason)).join("\n");
}
async function loadScan() {
  const s = await api("scan");
  $("scanBadge").textContent = s.plugin ? "Plugin aktiv"
    : s.installed ? "Plugin installiert, aber nicht aktiv: Oberfläche (GUI) ohne laufende Aufnahme neu starten"
      : "Zusatzpaket smartbouquetmanager-scan ist nicht installiert";
  $("scanAuto").checked = s.auto;
  $("scanAutoTake").checked = s.auto_take;
  $("scanLastTuner").checked = s.last_tuner;
  const lines = [];
  if (s.state) lines.push("Zustand: " + (SCAN_STATE[s.state] || s.state) + (s.reason ? " – " + s.reason : ""));
  if (s.command) lines.push("Letzter Befehl: " + s.command + (s.plugin ? "" : " (wartet auf das Plugin)"));
  if (s.current) {
    lines.push("Transponder " + Math.round(s.current.frequency / 1000) + " " + "HVLR"[s.current.polarization]
      + " an Tuner " + String.fromCharCode(65 + s.slot));
  }
  const signal = s.signal || {};
  if (signal.tuner_state) {
    lines.push("Signal: " + signal.tuner_state + Object.entries(signal).filter(([k]) => k !== "tuner_state")
      .map(([k, v]) => ", " + k + " " + v).join(""));
  }
  if (s.total) lines.push((s.total - s.remaining) + " von " + s.total + " Transpondern bearbeitet");
  $("scanState").textContent = lines.join("\n");
  $("scanProgress").value = s.total ? (s.total - s.remaining) / s.total : 0;
  $("tuners").replaceChildren(...(s.tuners || []).map((t) => el("li",
    t.name + ": " + (t.live ? "Live-TV (wird nicht benutzt)" : t.linked ? "an den Live-Tuner gekoppelt, nur im Standby" : t.usable ? "für den Suchlauf nutzbar" : "nicht nutzbar"))));
  $("scanRows").replaceChildren(...s.results.map((r) => {
    const tr = el("tr");
    const pick = el("td");
    if (r.state === "neu") {
      const box = el("input", null, {type: "checkbox", checked: picked.has(serviceKey(r)), onchange: () => {
        if (box.checked) picked.add(serviceKey(r)); else picked.delete(serviceKey(r));
        updatePick();
      }});
      box.setAttribute("aria-label", r.name + " auswählen");
      pick.append(box);
    }
    tr.append(pick, el("td", r.name + (r.previous ? " (bisher " + r.previous + ")" : "")),
      el("td", Math.round(r.frequency / 1000) + " " + "HVLR"[r.polarization]),
      el("td", r.state), el("td", r.encrypted ? "verschlüsselt" : "frei"));
    return tr;
  }));
  newKeys = s.results.filter((r) => r.state === "neu").map(serviceKey);
  for (const key of picked) if (!newKeys.includes(key)) picked.delete(key);
  updatePick();
  $("scanTakeState").textContent = takeoverText(s.takeover);
  $("scanLog").textContent = (s.log || []).slice().reverse()
    .map((l) => new Date(l.time * 1000).toLocaleTimeString("de-DE") + " " + l.text).join("\n");
}
async function startScan(mode, transponders) {
  const r = await api("scan/start", {mode, transponders});
  await loadScan();
  say(r.queued + " Transponder eingereiht.");
}
const STATE_NAMES = {BW: "Baden-Württemberg", BY: "Bayern", BE: "Berlin", BB: "Brandenburg", HB: "Bremen", HH: "Hamburg",
  HE: "Hessen", MV: "Mecklenburg-Vorpommern", NI: "Niedersachsen", NW: "Nordrhein-Westfalen", RP: "Rheinland-Pfalz",
  SL: "Saarland", SN: "Sachsen", ST: "Sachsen-Anhalt", SH: "Schleswig-Holstein", TH: "Thüringen"};
const THEME_NAMES = {news: "Nachrichten", documentary: "Dokumentationen", sport: "Sport", movies: "Filme",
  series: "Serien", kids: "Kinder", music: "Musik"};
const LINE_FIELDS = ["pinned", "favourites", "exclude"], LIST_FIELDS = ["interests", "themes"];
let profileLoaded = false;

async function loadPlanner() {
  if (profileLoaded) return;
  const f = $("planner").elements;
  for (const [value, name] of Object.entries(STATE_NAMES)) f.state.append(el("option", name, {value}));
  for (const field of LIST_FIELDS) {
    for (const [value, name] of Object.entries(THEME_NAMES)) f[field].append(el("option", name, {value}));
  }
  const [profile, bouquets] = [await api("profile"), await api("bouquets")];
  for (const b of bouquets.items) f.keep_bouquet.append(el("option", b.name, {value: b.id}));
  for (const [key, value] of Object.entries(profile)) {
    const field = key === "wish" ? $("wish") : f[key];
    if (!field) continue;
    if (field.type === "checkbox") field.checked = value;
    else if (LIST_FIELDS.includes(key)) for (const option of field.options) option.selected = value.includes(option.value);
    else field.value = LINE_FIELDS.includes(key) ? value.join("\n") : value;
  }
  profileLoaded = true;
}

function readProfile() {
  const f = $("planner").elements, profile = {wish: $("wish").value};
  for (const key of ["country", "state", "city", "era", "scope", "quality", "keep_bouquet"]) profile[key] = f[key].value;
  for (const key of ["hdplus", "paytv", "regional", "dedupe", "group_all"]) profile[key] = f[key].checked;
  for (const key of ["max_channels", "keep_first"]) profile[key] = Number(f[key].value || 0);
  for (const key of LINE_FIELDS) profile[key] = f[key].value.split("\n").map((v) => v.trim()).filter(Boolean);
  for (const key of LIST_FIELDS) profile[key] = [...f[key].selectedOptions].map((o) => o.value);
  return profile;
}

function planState(text, error) {
  $("planState").textContent = text;
  $("planState").className = error ? "error" : "";
}
// Feedback right at the buttons: the message line at the top is usually out of sight here.
async function makeProposal(ai) {
  const started = Date.now(), buttons = [$("planLocal"), $("planAi")];
  const running = () => planState((ai ? "KI-Anfrage läuft … " : "Plane … ") + Math.round((Date.now() - started) / 1000) + " s");
  buttons.forEach((b) => { b.disabled = true; });
  running();
  const timer = setInterval(running, 1000);
  try {
    await showPlan(ai);
  } catch (error) {
    planState((ai ? "KI-Planung fehlgeschlagen: " : "Planung fehlgeschlagen: ") + error.message, true);
    throw error;
  } finally {
    clearInterval(timer);
    buttons.forEach((b) => { b.disabled = false; });
  }
}

async function showPlan(ai) {
  const r = await api("planner", {profile: readProfile(), ai, consent: $("consent").checked});
  proposal = r.bouquets;
  const groups = r.bouquets.map((b) => ({title: b.name + " (" + b.items.length + " Sender)", text: (b.reason ? b.reason + "\n\n" : "") + b.items.map((i, n) =>
    (n + 1) + ". " + i.name + (i.quality ? " [" + i.quality + "]" : "") + (i.access === "frei" ? "" : " (" + i.access + ")")
    + (i.reason ? " – " + i.reason : "")).join("\n")}));
  const lines = [];
  if (r.missing.length) lines.push("Fest gewünscht, aber nicht verfügbar: " + r.missing.join(", "));
  if (r.not_found.length) lines.push("Üblich, aber nicht in Ihrer Senderliste: " + r.not_found.join(", "));
  if (r.blocked.length) lines.push("Ohne Berechtigung ausgelassen (" + r.blocked.length + "): " + r.blocked.join(", "));
  if (r.diagnostics.hint) lines.push("Kein Ergebnis: " + r.diagnostics.hint);
  lines.push(r.diagnostics.local_tv_services + " TV-Sender in lamedb, " + r.diagnostics.candidates + " Kandidaten");
  if (r.ai) {
    if (r.ai.notes) lines.push("Hinweis der KI: " + r.ai.notes);
    lines.push("Modell " + r.ai.model + ", Tokens " + (r.ai.tokens.input_tokens ?? "?") + " Eingabe / "
      + (r.ai.tokens.output_tokens ?? "?") + " Ausgabe, verworfene Kennungen: " + r.ai.rejected_ids);
  }
  showGroups(groups, lines.join("\n\n"));
  $("adopt").disabled = !proposal.length;
  const count = r.bouquets.reduce((sum, b) => sum + b.items.length, 0);
  const answer = [(r.ai ? "KI-Antwort" : "Ohne KI geplant") + ": " + count + " Sender in " + r.bouquets.length + " Bouquet(s). Siehe Vorschau."];
  answer.push(r.diagnostics.services + " Sender in lamedb, ohne Gruppe: " + r.diagnostics.unassigned
    + (r.diagnostics.excluded ? " (davon von Ihnen ausgeschlossen: " + r.diagnostics.excluded + ")" : ""));
  if (r.ai) answer.push("Von der KI eingeordnet: " + r.ai.placed_by_model + " von " + r.ai.candidates_sent + ", Rest lokal.");
  if (r.ai && r.ai.notes) answer.push("Hinweis der KI: " + r.ai.notes);
  if (r.diagnostics.hint) answer.push(r.diagnostics.hint);
  planState(answer.join("\n"), !count);
  const first = $("proposal").querySelector("details");
  if (first) first.open = true;
  say("Vorschlag prüfen und gegebenenfalls übernehmen.");
}

async function loadReceiver() {
  const items = (await api("receiver-bouquets")).items;
  $("receiverTitle").textContent = "Bouquets auf dem Receiver (" + items.length + ")";
  $("receiverList").replaceChildren(...items.map((b) => {
    const li = el("li"), box = el("details");
    box.append(el("summary", b.name + " (" + b.kind + ", " + b.refs.length + " Sender"
      + (b.skipped ? ", " + b.skipped + " Marker/Streams/unbekannte Einträge" : "") + (b.managed ? ", von dieser App" : "") + ")"),
      el("pre", b.refs.map((r, n) => (n + 1) + ". " + (names[r] || r)).join("\n")));
    const copy = el("button", "Als Kopie bearbeiten", {type: "button"});
    copy.disabled = !b.refs.length;
    copy.onclick = run(() => {
      create(b.kind, b.name).refs = [...b.refs];
      changed();
      say("Kopie als Entwurf angelegt. Speichern nicht vergessen." + (b.skipped ? " Nicht kopiert: " + b.skipped + " Einträge." : ""));
    });
    li.append(box, copy);
    return li;
  }));
}
async function loadTemplates() {
  const t = await api("templates");
  if ($("state").options.length === 1) {
    $("state").append(...Object.entries(t.states).map(([code, name]) => el("option", name, {value: code})));
  }
}
async function loadSnapshots() {
  const data = await api("snapshots");
  $("snapshots").replaceChildren(...data.items.map((s) => {
    const li = el("li", new Date(s.created).toLocaleString("de-DE") + " · " + s.reason + " · " + s.files.length + " Dateien ");
    li.append(el("button", "Wiederherstellen", {type: "button", onclick: run(async () => {
      if (!confirm("lamedb und Bouquets auf diesen Stand zurücksetzen? Der jetzige Stand wird vorher gesichert.")) return;
      const r = await api("snapshots/restore", {id: s.id, approved: true, no_recording: $("noRecording").checked});
      await loadSnapshots();
      say("Wiederhergestellt. " + (r.reloaded ? "Bouquets neu geladen; " : "") + "Senderliste am Receiver neu laden.");
    })}));
    return li;
  }));
}
function download(filename, content) {
  const link = el("a", null, {href: URL.createObjectURL(new Blob([content], {type: "text/plain"})), download: filename});
  link.click();
  URL.revokeObjectURL(link.href);
}
function showGroups(groups, note) {
  $("proposal").replaceChildren(...groups.map((g) => {
    const box = el("details");
    box.append(el("summary", g.title), el("pre", g.text));
    return box;
  }), el("p", note));
}
function showProposal(items, definitions) {
  proposal = items;
  if (definitions) $("rules").value = JSON.stringify(definitions, null, 2);
  showGroups(items.map((b) => ({title: b.name + " (" + b.kind + "): " + b.refs.length + " Sender",
    text: b.refs.map((r, n) => (n + 1) + ". " + (names[r] || r)).join("\n") || "Keine passenden Sender. Treffer ohne je ein Kriterium: "
      + Object.entries(b.diagnosis || {}).map(([key, count]) => key + " " + count).join(", ")})), items.length ? "" : "Kein Vorschlag.");
  $("adopt").disabled = !items.some((b) => b.refs.length);
}

$("login").onsubmit = run(async () => {
  await api("login", {password: $("password").value});
  $("password").value = "";
  await start();
});
$("logout").onclick = run(async () => { await api("logout", {}); showLogin(); });
for (const button of $("tabs").children) button.onclick = run(() => openTab(button.dataset.tab));
$("filters").onsubmit = run(() => loadServices(true));
$("filters").onchange = run(() => loadServices(true));
$("more").onclick = run(() => loadServices(false));
$("selectAll").onclick = () => { for (const box of $("serviceRows").querySelectorAll("input")) box.checked = true; };
$("addSelected").onclick = run(async () => {
  const rows = Array.from($("serviceRows").querySelectorAll("input:checked"), (box) => shown.find((r) => r.ref === box.value));
  if (!rows.length) throw new Error("Keine Sender ausgewählt");
  let bouquet = state.items.find((b) => b.id === $("target").value);
  if (!bouquet) {
    const name = prompt("Name des Bouquets", "Meine Favoriten");
    if (!name) return;
    bouquet = create(rows[0].kind, name);
  }
  if (rows.some((r) => r.kind !== bouquet.kind)) throw new Error("TV und Radio nicht mischen");
  bouquet.refs = Array.from(new Set(bouquet.refs.concat(rows.map((r) => r.ref))));
  fillCurrent(bouquet.id);
  await save();
  $("target").value = bouquet.id;
});
$("current").onchange = () => { selected.clear(); renderBouquet(); };
for (const [id, kind] of [["newTv", "tv"], ["newRadio", "radio"]]) {
  $(id).onclick = () => { const name = prompt("Name des Bouquets"); if (name) { create(kind, name); selected.clear(); renderBouquet(); } };
}
$("rename").onclick = () => { const b = current(); const name = b && prompt("Neuer Name", b.name); if (name) { b.name = name; changed(); } };
$("remove").onclick = () => { const b = current(); if (b && confirm("Entwurf " + b.name + " löschen?")) { state.items = state.items.filter((x) => x !== b); changed(); } };
$("up").onclick = () => move(-1);
$("down").onclick = () => move(1);
$("drop").onclick = removeSelected;
$("sortName").onclick = () => { const b = current(); if (b) { b.refs.sort((a, c) => (names[a] || a).localeCompare(names[c] || c, "de")); changed(); } };
$("save").onclick = run(save);
$("download").onclick = run(async () => {
  if (dirty) throw new Error("Bitte zuerst speichern");
  if (!current()) throw new Error("Kein Bouquet gewählt");
  const r = await api("export", {id: current().id});
  download(r.filename, r.content);
});
$("generate").onclick = run(async () => {
  let definitions;
  try { definitions = JSON.parse($("rules").value); } catch (e) { throw new Error("Regeln sind kein gültiges JSON"); }
  showProposal((await api("bouquets/generate", {rules: definitions})).items);
});
$("adopt").onclick = run(async () => {
  for (const b of proposal.filter((x) => x.refs.length)) create(b.kind, b.name).refs = b.refs;
  await save();
});
$("astra").onsubmit = (event) => event.preventDefault();
$("astraConsent").onchange = run(saveAstra);
$("astraInterval").onchange = run(saveAstra);
$("astraRefresh").onclick = run(refreshAstra);
for (const box of $("astra").querySelectorAll('input[type="checkbox"][name]')) box.onchange = run(loadChannels);
$("previewImport").onclick = run(() => importXlsx(false));
$("commitImport").onclick = run(() => importXlsx(true));
$("xlsx").onchange = () => { $("commitImport").disabled = true; };
$("importDetail").onclick = run(async () => {
  const r = await upload("detail", "imports/detail");
  say(r.name + ": " + r.updated + " Katalogeinträge ergänzt");
});
$("channelText").oninput = run(loadChannels);
$("channelStatus").onchange = run(loadChannels);
$("makePlan").onclick = run(makePlan);
$("doApply").onclick = run(async () => {
  if (!confirm("Angezeigte Änderungen jetzt auf den Receiver schreiben?")) return;
  $("doApply").disabled = true;
  const r = await api("apply", {plan_id: plan.id, approved: true, no_recording: $("noRecording").checked});
  await loadBackups();
  say("Übernommen, Backup " + r.backup + (r.reloaded ? ". Senderlisten neu geladen." : ". Bitte Senderlisten am Receiver neu laden."));
});
$("sortHabit").onclick = run(async () => {
  const bouquet = current();
  if (!bouquet) return;
  await loadPlanner();
  bouquet.refs = (await api("bouquets/sort", {refs: bouquet.refs, profile: readProfile()})).refs;
  changed();
  say("Nach Region und Jahrzehnt aus dem Assistenten sortiert. Noch nicht gespeichert.");
});
$("planLocal").onclick = run(() => makeProposal(false));
$("planAi").onclick = run(() => makeProposal(true));
$("settings").onsubmit = run(async () => {
  const f = $("settings").elements;
  await api("settings", {openai_model: f.openai_model.value, openai_daily_limit: Number(f.openai_daily_limit.value),
    openai_max_output_tokens: Number(f.openai_max_output_tokens.value), openai_timeout: Number(f.openai_timeout.value)});
  say("Gespeichert.");
});
$("keyForm").onsubmit = run(async () => {
  const key = $("apiKey").value.trim();
  if (!key) throw new Error("Bitte einen Schlüssel eingeben");
  await setKey(key);
  say("Schlüssel gespeichert.");
});
$("deleteKey").onclick = run(async () => {
  if (!confirm("Gespeicherten API-Schlüssel löschen?")) return;
  await setKey("");
  say("Schlüssel gelöscht.");
});
$("loadModels").onclick = run(async () => {
  const r = await api("openai-models", {});
  fillModels(r.items, $("settings").elements.openai_model.value);
  say(r.items.length + " Modelle geladen. Bitte wählen und speichern.");
});
for (const button of document.querySelectorAll("[data-template]")) {
  button.onclick = run(async () => {
    showProposal((await api("bouquets/template", {template: button.dataset.template, state: $("state").value})).items);
  });
}
$("snapshot").onclick = run(async () => {
  await api("snapshots", {});
  await loadSnapshots();
  say("Gesichert.");
});
$("scanMissing").onclick = run(() => startScan("missing"));
$("scanAll").onclick = run(() => startScan("all"));
$("scanOne").onclick = run(() => startScan("selected", [$("scanTarget").value]));
for (const [id, command] of [["scanPause", "pause"], ["scanResume", "resume"], ["scanAbort", "abort"]]) {
  $(id).onclick = run(async () => { await api("scan/command", {command}); await loadScan(); });
}
$("scanSelectAll").onclick = run(async () => { newKeys.forEach((k) => picked.add(k)); await loadScan(); });
$("scanTake").onclick = run(async () => {
  if (!confirm(picked.size + " Sender in die lamedb übernehmen? Vorher wird gesichert.")) return;
  const r = await api("scan/takeover", {services: [...picked].map((k) => k.split(":").map(Number)),
    approved: true, no_recording: $("noRecording").checked});
  picked.clear();
  await loadScan();
  say(r.requested + " Sender zur Übernahme gegeben. Sicherung: " + r.backup);
});
$("scanLastTuner").onchange = run(() => api("settings", {scan_last_tuner: $("scanLastTuner").checked}));
$("scanAutoTake").onchange = run(async () => {
  const on = $("scanAutoTake").checked;
  if (on && !confirm("Neue Sender künftig ohne Rückfrage in die lamedb übernehmen?")) { $("scanAutoTake").checked = false; return; }
  await api("settings", {scan_auto_take: on});
});
$("scanAuto").onchange = run(() => api("settings", {scan_auto: $("scanAuto").checked}));
// not through run(): a background refresh must not wipe the message line
setInterval(() => { if ($("scan").classList.contains("active") && !document.hidden) loadScan().catch((e) => say(e.message, true)); }, 3000);
$("diagnose").onclick = run(async () => { $("diagnostics").textContent = JSON.stringify(await api("diagnostics"), null, 2); });
$("update").onclick = run(async () => {
  const r = await api("update-check", {});
  $("updateResult").textContent = JSON.stringify(r, null, 2) + "\nInstallation erfolgt manuell laut Anleitung.";
});
window.onbeforeunload = () => (dirty ? true : undefined);
$("rules").value = JSON.stringify([{name: "Frei HD/UHD", kind: "tv", filter: {access: "fta", qualities: ["HD", "UHD"]}, sort: ["public_first", "quality", "name"]}], null, 2);
run(start)();
