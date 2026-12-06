// Telefonul: cheie ECDSA P-256 ne-exportabilă (Web Crypto), păstrată în IndexedDB.
// Întâlnirea prin QR, cu semnătură dublă (contractul 6). Fără framework.

const $ = (id) => document.getElementById(id);
let cheie = null;       // {privateKey, publicKey}
let pubJwk = null;
let telefonId = null;
let pollSesiune = null;
let cititor = null;
const tStart = Date.now();

// ---------- IndexedDB (cheia secretă rămâne pe telefon, ne-exportabilă) ----------
function idb() {
  return new Promise((ok, err) => {
    const r = indexedDB.open("cele-trei-chei", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("k");
    r.onsuccess = () => ok(r.result);
    r.onerror = () => err(r.error);
  });
}
async function idbGet(k) {
  const db = await idb();
  return new Promise((ok) => { const r = db.transaction("k").objectStore("k").get(k); r.onsuccess = () => ok(r.result); });
}
async function idbPut(k, v) {
  const db = await idb();
  return new Promise((ok) => { const t = db.transaction("k", "readwrite"); t.objectStore("k").put(v, k); t.oncomplete = ok; });
}
async function idbClear() {
  const db = await idb();
  return new Promise((ok) => { const t = db.transaction("k", "readwrite"); t.objectStore("k").clear(); t.oncomplete = ok; });
}

// ---------- utilitare ----------
function b64u(buf) {
  let s = ""; new Uint8Array(buf).forEach((b) => (s += String.fromCharCode(b)));
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
// Exact ca Python: json.dumps(sort_keys=True, separators=(',',':'), ensure_ascii=False). Toate valorile sunt șiruri.
function canonic(obj) {
  const o = {}; Object.keys(obj).sort().forEach((k) => (o[k] = obj[k]));
  return JSON.stringify(o);
}
const amprenta = (jwk) => jwk.x + "." + jwk.y;
async function semneaza(text) {
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, cheie.privateKey, new TextEncoder().encode(text));
  return b64u(sig);   // Web Crypto dă direct formatul raw r||s (64 de bytes)
}
async function api(cale, corp) {
  const r = await fetch(cale, corp ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corp) } : {});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || ("eroare " + r.status));
  return j;
}
function arata(text, tip) { $("mesaj").textContent = text; $("mesaj").className = tip || ""; }

// ---------- pornire ----------
async function init() {
  if (!window.isSecureContext || !crypto.subtle) { $("eroare-securitate").hidden = false; return; }
  const salvat = await idbGet("identitate");
  if (salvat) {
    ({ cheie, pubJwk, telefonId } = salvat);
    ecranPrincipal();
  } else {
    $("ecran-inscriere").hidden = false;
  }
}

$("btn-inscriere").onclick = async () => {
  try {
    $("btn-inscriere").disabled = true;
    cheie = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, false, ["sign", "verify"]);
    const jwk = await crypto.subtle.exportKey("jwk", cheie.publicKey);   // doar cheia publică
    pubJwk = { kty: jwk.kty, crv: jwk.crv, x: jwk.x, y: jwk.y };
    const r = await api("/api/inscriere", {
      pubkey_jwk: pubJwk, label: $("label").value, buletin: $("buletin").checked,
      website: $("website").value, durata_ms: Date.now() - tStart,
    });
    telefonId = r.telefon_id;
    await idbPut("identitate", { cheie, pubJwk, telefonId });
    $("ecran-inscriere").hidden = true;
    ecranPrincipal();
  } catch (e) {
    alert(e.message); $("btn-inscriere").disabled = false;
  }
};

// Ceasul telefonului, aliniat cu serverul: în sală, două telefoane se împerechează după momentul exact al șocului.
let decalajCeas = null;
async function sincronizeazaCeasul() {
  let celMaiBunRtt = Infinity;
  for (let i = 0; i < 5; i++) {
    try {
      const t0 = Date.now();
      const r = await api("/api/timp");
      const t1 = Date.now();
      if (t1 - t0 < celMaiBunRtt) { celMaiBunRtt = t1 - t0; decalajCeas = r.t + (t1 - t0) / 2 - t1; }
    } catch (e) { /* încercăm data viitoare */ }
  }
}

function ecranPrincipal() {
  $("ecran-principal").hidden = false;
  const codSite = new URLSearchParams(location.search).get("verif");   // venit din QR-ul unui site
  if (codSite) deschideVerificare(codSite);
  sincronizeazaCeasul();
  setInterval(sincronizeazaCeasul, 60000);
  actualizeazaProfil();
  setInterval(actualizeazaProfil, 3000);
}

// ce scrie pe ecran pentru fiecare status (valorile interne rămân gri / partial / deplin / respins)
const NUME_STATUS = { gri: "neidentificat", partial: "verificat", deplin: "verificat complet (gov)", respins: "respins" };
async function actualizeazaProfil() {
  try {
    const p = await api("/api/profil/" + telefonId);
    $("status").textContent = p.radacina ? "verificat complet · super" : (NUME_STATUS[p.status] || p.status);
    $("status").className = "status " + p.status;
    $("nume").textContent = p.label;
    $("nr").textContent = p.nr_intalniri;
    $("zi").textContent = p.zi;
    $("cod").textContent = p.ultim_cod || "";
    $("provocare").hidden = !p.provocare;
    afiseazaCereriNas(p.cereri_nas || []);
    afiseazaPortofel(p.aprobari || []);
    if (!p.buletin && !p.radacina && p.status !== "deplin" && p.status !== "respins") actualizeazaNasi(); else $("nas-fin").hidden = true;
    // telefon respins: nu mai poate face întâlniri (serverul refuză oricum); spunem clar de ce
    for (const b of ["btn-atinge", "btn-atinge-manual", "btn-qr", "btn-scan", "btn-qr-text"]) if ($(b)) $(b).disabled = !!p.respins;
    if (p.respins) arata("Acest telefon a fost respins: e a doua identitate a aceluiași om. Nu mai poate face întâlniri.", "err");
    if (p.provocare) $("provocare-sec").textContent = p.provocare.secunde;
  } catch (e) {
    // După „Resetare completă” în /admin, telefonul nu mai există pe server: ne reînscriem.
    if (String(e.message).includes("telefon necunoscut")) { await idbClear(); location.reload(); }
  }
}

// ---------- A: arată QR ----------
$("btn-qr").onclick = async () => {
  opresteScanarea();
  clearInterval(pollSesiune);
  try {
    const s = await api("/api/intalnire/start", { telefon_id: telefonId });
    $("zona-qr").hidden = false;
    $("qr").innerHTML = "";
    // QR-ul conține doar codul scurt (8 caractere): puține pătrățele, se scanează ușor de pe ecran.
    new QRCode($("qr"), { text: s.session_id, width: 280, height: 280, correctLevel: QRCode.CorrectLevel.L });
    $("cod-scurt").textContent = s.session_id;
    arata("Arată codul celuilalt telefon. Expiră în " + s.expira_in + " s.");
    pollSesiune = setInterval(() => verificaSesiune(s), 1500);
  } catch (e) { arata(e.message, "err"); }
};

async function verificaSesiune(s) {
  try {
    const st = await api("/api/intalnire/" + s.session_id);
    if (st.stare !== "semnat_b") return;
    clearInterval(pollSesiune);
    // A semnează exact același mesaj pe care l-a semnat B
    const text = canonic({ nonce: s.nonce, pk_a: s.pk_a, pk_b: st.pk_b, session_id: s.session_id, ts: st.ts });
    const sig = await semneaza(text);
    await api("/api/intalnire/confirma", { session_id: s.session_id, sig_a: sig });
    $("zona-qr").hidden = true;
    arata("Întâlnire semnată de amândoi cu " + st.label_b + ".", "ok");
    actualizeazaProfil();
  } catch (e) { clearInterval(pollSesiune); arata(e.message, "err"); }
}

// ---------- B: scanează ----------
$("btn-scan").onclick = async () => {
  clearInterval(pollSesiune);
  $("zona-qr").hidden = true;
  $("zona-scan").hidden = false;
  arata("Îndreaptă camera spre QR.");
  try {
    cititor = new Html5Qrcode("cititor", { experimentalFeatures: { useBarCodeDetectorIfSupported: true } });
    await cititor.start({ facingMode: "environment" },
      { fps: 15, qrbox: (w, h) => { const m = Math.floor(Math.min(w, h) * 0.8); return { width: m, height: m }; },
        videoConstraints: { facingMode: "environment", width: { ideal: 1280 }, height: { ideal: 720 },
                            advanced: [{ focusMode: "continuous" }] } },
      async (text) => {
      await opresteScanarea();
      await alatura(text);
    });
  } catch (e) { arata("Camera nu a pornit: " + e + ". Folosește varianta cu text.", "err"); }
};

async function opresteScanarea() {
  if (cititor) { try { await cititor.stop(); } catch (e) {} cititor = null; }
  $("zona-scan").hidden = true;
}

$("btn-qr-text").onclick = () => alatura($("qr-text").value);

async function alatura(cod) {
  try {
    cod = String(cod || "").trim().toUpperCase();
    if (!cod) { arata("Scrie codul de sub QR.", "err"); return; }
    const q = await api("/api/intalnire/" + encodeURIComponent(cod) + "/info");   // nonce-ul și cheia lui A
    const ts = String(Date.now());
    const text = canonic({ nonce: q.nonce, pk_a: q.pk_a, pk_b: amprenta(pubJwk), session_id: q.session_id, ts });
    const sig = await semneaza(text);
    await api("/api/intalnire/alatura", { session_id: q.session_id, telefon_id_b: telefonId, ts, sig_b: sig });
    arata("Ai semnat pentru întâlnirea cu " + q.label_a + ". Se așteaptă semnătura lui…");
    setTimeout(actualizeazaProfil, 4000);
  } catch (e) { arata(e.message, "err"); }
}

// ---------- „Ciocnirea”: atingerea telefoanelor, detectată cu accelerometrul ----------
let armat = false, ultimaAtingere = 0, ultimaAcc = null, ascultMiscarea = false, maxSenzor = 0, timerArmat = null;

$("btn-atinge").onclick = async () => {
  opresteScanarea(); clearInterval(pollSesiune); $("zona-qr").hidden = true;
  try {
    // iPhone cere permisiunea pentru senzori, o singură dată, după o apăsare de buton
    if (typeof DeviceMotionEvent !== "undefined" && typeof DeviceMotionEvent.requestPermission === "function") {
      const r = await DeviceMotionEvent.requestPermission();
      if (r !== "granted") { arata("Fără acces la senzori. Folosește „Atinge manual” sau QR.", "err"); }
    }
  } catch (e) { /* unele browsere nu cer permisiune */ }
  if (!ascultMiscarea) { window.addEventListener("devicemotion", laMiscare); ascultMiscarea = true; }
  $("zona-atinge").hidden = false;
  $("atinge-text").textContent = "Loviți ușor telefoanele unul de altul";
  arata("");
  armat = true; maxSenzor = 0;
  clearTimeout(timerArmat);
  timerArmat = setTimeout(() => { if (armat) { armat = false; arata("N-a fost simțită nicio atingere. Apasă din nou.", "err"); } }, 15000);
};

function laMiscare(e) {
  const a = e.accelerationIncludingGravity || e.acceleration;
  if (!a || a.x == null) return;
  if (ultimaAcc) {
    // schimbarea bruscă a accelerației (un „șoc”), independentă de cum e ținut telefonul
    const d = Math.hypot(a.x - ultimaAcc.x, a.y - ultimaAcc.y, a.z - ultimaAcc.z);
    if (d > maxSenzor) { maxSenzor = d; $("senzor").textContent = d.toFixed(0); }
    if (armat && d > Number($("prag").value) && Date.now() - ultimaAtingere > 1500) {
      ultimaAtingere = Date.now(); armat = false; clearTimeout(timerArmat);
      const tLovire = decalajCeas === null ? null : ultimaAtingere + decalajCeas;   // momentul șocului, ora serverului
      if (navigator.vibrate) navigator.vibrate(80);
      trimiteAtingere(tLovire);
    }
  }
  ultimaAcc = { x: a.x, y: a.y, z: a.z };
}

$("btn-atinge-manual").onclick = () => { armat = false; clearTimeout(timerArmat); trimiteAtingere(null); };

function rearmeaza(text) {
  // după o încercare ratată, telefonul ascultă din nou senzorul: oamenii doar mai lovesc o dată
  $("atinge-text").textContent = text;
  armat = true; maxSenzor = 0;
  clearTimeout(timerArmat);
  timerArmat = setTimeout(() => { if (armat) { armat = false; arata("N-a fost simțită nicio atingere. Apasă din nou.", "err"); } }, 15000);
}

async function trimiteAtingere(tLovire) {
  try {
    $("atinge-text").textContent = "Atingere simțită, caut celălalt telefon…";
    const corp = { telefon_id: telefonId };
    if (tLovire !== null && tLovire !== undefined) corp.t_lovire = tLovire;
    const { atingere_id } = await api("/api/ciocnire", corp);
    let p = null;
    for (let i = 0; i < 24 && !p; i++) {          // până la ~6 s
      await new Promise((r) => setTimeout(r, 250));
      const st = await api("/api/ciocnire/" + atingere_id);
      if (st.stare === "pereche") p = st;
    }
    if (!p) throw new Error("celălalt telefon nu a simțit atingerea; mai loviți o dată");
    // ambele telefoane semnează exact același mesaj (contractul 6)
    const text = canonic({ nonce: p.nonce, pk_a: p.pk_a, pk_b: p.pk_b, session_id: p.session_id, ts: p.ts });
    const sig = await semneaza(text);
    let r = await api("/api/ciocnire/semneaza", { session_id: p.session_id, telefon_id: telefonId, sig });
    for (let i = 0; i < 20 && r.stare !== "acceptat"; i++) {
      await new Promise((res) => setTimeout(res, 300));
      r = await api("/api/intalnire/" + p.session_id);
    }
    if (r.stare !== "acceptat") throw new Error("celălalt telefon nu a semnat");
    $("zona-atinge").hidden = true;
    arata("Întâlnire semnată de amândoi cu " + p.altul + ".", "ok");
    actualizeazaProfil();
  } catch (e) {
    arata(e.message, "err");
    if (/mai lovi/.test(e.message)) { rearmeaza("Mai loviți o dată telefoanele"); return; }
    $("atinge-text").textContent = "Nu a mers.";
  }
}

$("btn-reset").onclick = async () => {
  if (!confirm("Ștergi cheia de pe acest telefon? Vei apărea ca un telefon nou.")) return;
  await idbClear(); location.reload();
};

init();


// ---------- Pasul 7: răspund pentru un agent AI ----------
let cerereAgent = null;
function mesajAgent(t, tip) { $("agent-mesaj").textContent = t; $("agent-mesaj").className = tip || ""; }

$("btn-agent-vezi").onclick = async () => {
  try {
    const cod = $("agent-cod").value.trim().toUpperCase();
    const c = await api("/api/agent/cerere/" + encodeURIComponent(cod));
    cerereAgent = { cod, ...c };
    $("agent-id").textContent = c.agent.slice(0, 10) + "…";
    $("agent-scop").textContent = c.scop;
    $("agent-cerere").hidden = false;
    mesajAgent("");
  } catch (e) { mesajAgent(e.message, "err"); }
};

$("btn-agent-semneaza").onclick = async () => {
  if (!cerereAgent) return;
  try {
    const expira = String(Math.floor(Date.now() / 1000) + 3600);
    const text = canonic({ agent: cerereAgent.agent, cod: cerereAgent.cod, expira, om: amprenta(pubJwk), scop: cerereAgent.scop });
    const sig = await semneaza(text);
    await api("/api/delegare", { telefon_id: telefonId, cod: cerereAgent.cod, expira, sig });
    mesajAgent("Gata: răspunzi pentru agent o oră. Dacă îți pierzi încrederea, agentul e oprit pe loc.", "ok");
    $("agent-cerere").hidden = true; cerereAgent = null;
  } catch (e) { mesajAgent(e.message, "err"); }
};


// ---------- Un site îți cere acordul: „dovedește că ești om”, în locul CAPTCHA-ului ----------
let verifCurenta = null;
function mesajVerif(t, tip) { $("verif-mesaj").textContent = t; $("verif-mesaj").className = tip || ""; }

async function deschideVerificare(cod) {
  try {
    const v = await api("/api/verificare/" + encodeURIComponent(cod.trim().toUpperCase()) + "/info");
    if (v.stare !== "astept") throw new Error("cererea a primit deja un răspuns");
    verifCurenta = v;
    $("verif-site").textContent = v.site;
    $("verif-scop").textContent = v.scop ? "Pentru: " + v.scop : "";
    $("verif-afla").textContent = v.afla.join(" și ");
    $("verif-nu").textContent = v.nu_afla.join(", ");
    $("btn-verif-da").disabled = $("btn-verif-nu").disabled = false;
    mesajVerif("");
    $("verif").hidden = false;
    $("verif").scrollIntoView({ behavior: "smooth", block: "center" });
  } catch (e) { alert(e.message); }
}

async function raspundeVerificare(raspuns) {
  if (!verifCurenta) return;
  try {
    $("btn-verif-da").disabled = $("btn-verif-nu").disabled = true;
    const text = canonic({ cod: verifCurenta.cod, raspuns, site: verifCurenta.site });
    const sig = await semneaza(text);          // acordul e semnat cu cheia de pe telefon
    await api("/api/verificare/raspuns", { cod: verifCurenta.cod, telefon_id: telefonId, raspuns, sig });
    const codFolosit = verifCurenta.cod;
    verifCurenta = null;
    history.replaceState(null, "", location.pathname);
    if (raspuns === "nu") { mesajVerif("Ai refuzat. Site-ul nu a aflat nimic."); setTimeout(() => { $("verif").hidden = true; }, 4000); return; }
    mesajVerif("Aștept răspunsul site-ului…");
    arataRezultatSite(codFolosit);
  } catch (e) { mesajVerif(e.message, "err"); $("btn-verif-da").disabled = $("btn-verif-nu").disabled = false; }
}

$("btn-verif-da").onclick = () => raspundeVerificare("da");
$("btn-verif-nu").onclick = () => raspundeVerificare("nu");
$("btn-verif-cod").onclick = () => deschideVerificare($("verif-cod").value);


// ---------- Garanția de naș (om nou fără buletin) ----------
let cereriNasAfisate = "";
function afiseazaCereriNas(cereri) {
  const cheie = cereri.map((c) => c.cerere).join(",");
  if (cheie === cereriNasAfisate) return;              // nu redesenăm cât timp omul citește
  cereriNasAfisate = cheie;
  $("nas-cereri").innerHTML = cereri.map((c) => `
    <div class="card" style="border-color:#2f855a;background:#0f2118" data-cerere="${c.cerere}">
      <div style="font-size:19px;font-weight:600">🤝 ${esc(c.label)} îți cere garanția de naș</div>
      <div class="mic" style="margin:4px 0 10px">Îl cunoști și răspunzi pentru el de acum? Dacă se dovedește fals,
        pierzi și tu din încredere. Altfel, aplicăm regula normală: 3 zile de întâlniri.</div>
      <button onclick="raspundeNas(${c.cerere}, '${esc(c.fin)}', 'garantez')">Garantez de acum</button>
      <button class="sec" onclick="raspundeNas(${c.cerere}, '${esc(c.fin)}', 'asteapta')">Să mai aștepte (3 zile)</button>
      <div class="nas-mesaj"></div>
    </div>`).join("");
  $("nas-cereri").hidden = !cereri.length;
  if (cereri.length && navigator.vibrate) navigator.vibrate([60, 60, 60]);   // „notificarea” pe telefonul nașului
}
function esc(t) { return String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

async function raspundeNas(cerere, fin, raspuns) {
  const card = document.querySelector(`[data-cerere="${cerere}"]`);
  try {
    card.querySelectorAll("button").forEach((b) => (b.disabled = true));
    const sig = await semneaza(canonic({ cerere: String(cerere), fin, nas: telefonId, raspuns }));
    await api("/api/nas/raspuns", { cerere, nas: telefonId, raspuns, sig });
    card.querySelector(".nas-mesaj").textContent = raspuns === "garantez" ? "Gata: garantezi pentru el de acum." : "Ok: rămâne regula de 3 zile.";
    card.querySelector(".nas-mesaj").className = "nas-mesaj ok";
  } catch (e) {
    card.querySelector(".nas-mesaj").textContent = e.message; card.querySelector(".nas-mesaj").className = "nas-mesaj err";
    card.querySelectorAll("button").forEach((b) => (b.disabled = false));
  }
}

let nasiAfisati = "";
async function actualizeazaNasi() {
  try {
    const lista = await api("/api/nas/posibili/" + telefonId);
    $("nas-fin").hidden = !lista.length;
    const cheie = JSON.stringify(lista);
    if (cheie === nasiAfisati) return;
    nasiAfisati = cheie;
    const STARI = { cerut: "așteaptă răspunsul…", garantat: "garantează pentru tine ✓", amanat: "a zis să vă mai cunoașteți (3 zile)" };
    $("nas-lista").innerHTML = lista.map((n) => n.stare
      ? `<div style="padding:8px 0">${esc(n.label)}: <span class="${n.stare === "garantat" ? "ok" : "mic"}">${STARI[n.stare] || n.stare}</span></div>`
      : `<button class="sec" onclick="cereNas('${esc(n.id)}')">Cere-i lui ${esc(n.label)} garanția</button>`).join("");
  } catch (e) { /* încercăm la următorul profil */ }
}
async function cereNas(nas) {
  try { await api("/api/nas/cerere", { fin: telefonId, nas }); nasiAfisati = ""; actualizeazaNasi(); }
  catch (e) { alert(e.message); }
}


// ---------- Portofel: ce au aprobat site-urile pentru acest om (de ex. biletul de la Arena 2080) ----------
let portofelAfisat = "";
function afiseazaPortofel(lista) {
  const cheie = JSON.stringify(lista);
  if (cheie === portofelAfisat) return;
  const nou = portofelAfisat !== "" && lista.some((a) => a.bilet) && !portofelAfisat.includes('"bilet":true');
  portofelAfisat = cheie;
  $("portofel").hidden = !lista.length;
  $("portofel-lista").innerHTML = lista.map((a) => `
    <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-top:1px solid #333">
      <div><b>${esc(a.site)}</b><br><span class="mic">${a.bilet ? "bilet · un om = un bilet" : "a verificat că ești om"}${a.ora ? " · " + esc(a.ora) : ""}</span></div>
      <div style="font-size:22px">${a.bilet ? "🎟️" : "✓"}</div>
    </div>`).join("");
  if (nou && navigator.vibrate) navigator.vibrate([80, 40, 80]);
}


// Rezultatul de la site (bilet / refuz) apare aici, pe telefon; site-ul arată doar QR-ul pentru următorul om.
async function arataRezultatSite(cod) {
  let r = null;
  for (let i = 0; i < 20; i++) {
    await new Promise((ok) => setTimeout(ok, 800));
    try { r = await api("/api/verificare/" + cod + "/rezultat"); } catch (e) { continue; }
    if (r.gata) break;
  }
  const STATUS = { deplin: "verificat complet (gov)", partial: "verificat", gri: "neidentificat", respins: "respins de rețea" };
  if (!r || !r.gata) { mesajVerif("Site-ul nu a răspuns. Verifică pe ecranul site-ului.", "err"); return; }
  const ok = !!r.ok;
  let titlu, text;
  if (ok) { titlu = "🎟️ Bilet cumpărat ✓"; text = `Ești om, verificat de alți oameni (${STATUS[r.status] || r.status}). Fără niciun CAPTCHA. Biletul e în Portofel.`; }
  else if (/deja/.test(r.motiv || "")) { titlu = "Ai deja un bilet"; text = "Îl găsești mai jos, în Portofel. Același om are același cod anonim pe acest site, oricâte conturi ar deschide."; }
  else { titlu = "Nu putem vinde biletul"; text = (r.motiv || "").replace(/^./, (c) => c.toUpperCase()) + "."; }
  const afla = r.status
    ? `Ce a aflat ${esc(r.site)}: status <b>${esc(r.status)}</b>, cod anonim <code>${esc(String(r.pseudonim || "").slice(0, 14))}…</code>. Atât.`
      + (r.atestare ? "<br>Atestare semnată de registru: <b class='ok'>verificată ✓</b>" : "")
    : "";
  $("verif-mesaj").className = "";
  $("verif-mesaj").innerHTML = `
    <div style="margin-top:12px;padding:14px;border-radius:12px;border:1px solid ${ok ? "#2f855a" : "#c53030"};background:${ok ? "#0f2118" : "#2a1212"}">
      <div style="font-size:20px;font-weight:700">${titlu}</div>
      <div style="margin-top:6px">${esc(text)}</div>
      <div class="mic" style="margin-top:8px">${afla}</div>
    </div>
    <button class="sec" onclick="document.getElementById('verif').hidden = true">Închide</button>`;
  if (navigator.vibrate) navigator.vibrate(ok ? [80, 40, 80] : [200]);
  actualizeazaProfil();
}
