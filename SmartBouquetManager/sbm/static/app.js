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
  catalog: loadChannels,
  bouquets: async () => { await loadNames(); renderBouquet(); },
  apply: loadBackups,
  assistant: async () => {},
  system: loadSettings,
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
  $("count").textContent = shown.length + " von " + data.total;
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

async function loadChannels() {
  const query = new URLSearchParams({text: $("channelText").value, status: $("channelStatus").value, limit: 100});
  const request = ++channelRequest;
  const data = await api("channels?" + query);
  if (request !== channelRequest) return;
  $("channelCount").textContent = data.items.length + " von " + data.total + " angezeigt";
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
      el("td", c.match.status), cell);
    return tr;
  }));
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
  if (commit) await loadChannels();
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

async function loadSettings() {
  const s = await api("settings");
  const defaults = {openai_model: "", openai_daily_limit: 10, openai_max_output_tokens: 4000, openai_timeout: 60};
  for (const [key, value] of Object.entries(defaults)) $("settings").elements[key].value = s[key] ?? value;
  $("keyState").textContent = s.openai_key_present
    ? "API-Schlüssel vorhanden."
    : "Kein API-Schlüssel. Auf dem Receiver als openai.key (Rechte 600) im Datenverzeichnis ablegen.";
}

function download(filename, content) {
  const link = el("a", null, {href: URL.createObjectURL(new Blob([content], {type: "text/plain"})), download: filename});
  link.click();
  URL.revokeObjectURL(link.href);
}
function showProposal(items, definitions) {
  proposal = items;
  if (definitions) $("rules").value = JSON.stringify(definitions, null, 2);
  $("proposal").textContent = items.map((b) => b.name + " (" + b.kind + "): " + b.refs.length + " Sender\n  "
    + b.refs.slice(0, 30).map((r) => names[r] || r).join(", ")).join("\n");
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
$("ask").onclick = run(async () => {
  say("Anfrage läuft …");
  const r = await api("assistant", {prompt: $("prompt").value, consent: $("consent").checked});
  await openTab("bouquets");
  $("rules").parentElement.open = true;
  showProposal(r.proposal, r.rules);
  say("Vorschlag prüfen und gegebenenfalls übernehmen.");
});
$("settings").onsubmit = run(async () => {
  const f = $("settings").elements;
  await api("settings", {openai_model: f.openai_model.value, openai_daily_limit: Number(f.openai_daily_limit.value),
    openai_max_output_tokens: Number(f.openai_max_output_tokens.value), openai_timeout: Number(f.openai_timeout.value)});
  say("Gespeichert.");
});
$("diagnose").onclick = run(async () => { $("diagnostics").textContent = JSON.stringify(await api("diagnostics"), null, 2); });
$("update").onclick = run(async () => {
  const r = await api("update-check", {});
  $("updateResult").textContent = JSON.stringify(r, null, 2) + "\nInstallation erfolgt manuell laut Anleitung.";
});
window.onbeforeunload = () => (dirty ? true : undefined);
$("rules").value = JSON.stringify([{name: "Frei HD/UHD", kind: "tv", filter: {access: "fta", qualities: ["HD", "UHD"]}, sort: ["public_first", "quality", "name"]}], null, 2);
run(start)();
