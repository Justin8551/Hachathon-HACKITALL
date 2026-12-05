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

function ecranPrincipal() {
  $("ecran-principal").hidden = false;
  actualizeazaProfil();
  setInterval(actualizeazaProfil, 3000);
}

async function actualizeazaProfil() {
  try {
    const p = await api("/api/profil/" + telefonId);
    $("status").textContent = p.radacina ? "deplin · rădăcină" : p.status;
    $("status").className = "status " + p.status;
    $("nume").textContent = p.label;
    $("nr").textContent = p.nr_intalniri;
    $("zi").textContent = p.zi;
    $("cod").textContent = p.ultim_cod || "";
  } catch (e) { /* serverul poate fi repornit; reîncercăm */ }
}

// ---------- A: arată QR ----------
$("btn-qr").onclick = async () => {
  opresteScanarea();
  clearInterval(pollSesiune);
  try {
    const s = await api("/api/intalnire/start", { telefon_id: telefonId });
    $("zona-qr").hidden = false;
    $("qr").innerHTML = "";
    new QRCode($("qr"), { text: JSON.stringify({ s: s.session_id, n: s.nonce, pk: s.pk_a }), width: 240, height: 240 });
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
    cititor = new Html5Qrcode("cititor");
    await cititor.start({ facingMode: "environment" }, { fps: 10, qrbox: 220 }, async (text) => {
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

async function alatura(textQr) {
  try {
    const q = JSON.parse(textQr);
    const ts = String(Date.now());
    const text = canonic({ nonce: q.n, pk_a: q.pk, pk_b: amprenta(pubJwk), session_id: q.s, ts });
    const sig = await semneaza(text);
    await api("/api/intalnire/alatura", { session_id: q.s, telefon_id_b: telefonId, ts, sig_b: sig });
    arata("Ai semnat. Se așteaptă și semnătura celuilalt telefon…");
    setTimeout(actualizeazaProfil, 4000);
  } catch (e) { arata(e.message, "err"); }
}

$("btn-reset").onclick = async () => {
  if (!confirm("Ștergi cheia de pe acest telefon? Vei apărea ca un telefon nou.")) return;
  await idbClear(); location.reload();
};

init();
