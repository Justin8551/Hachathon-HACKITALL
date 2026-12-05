#!/bin/bash
# Pasul 3b (Justin): QR cu cod scurt (scanare usoara) + cod tastat de mana. Ruleaza din radacina repo-ului.
set -e
if [ ! -f app/rules_adapter.py ]; then echo "Ruleaza intai pas4-5_justin.sh"; exit 1; fi
cat > 'app/intalniri.py' <<'EOF_APP_INTALNIRI_PY'
"""Logica pentru înscriere și întâlnirea prin QR (R1, semnătura dublă). Fără FastAPI, ca să fie ușor de testat.

Fluxul (contractul 6):
  A: start -> primește {session_id, nonce} și le pune în QR, împreună cu amprenta cheii lui (pk_a).
  B: scanează, construiește mesajul {nonce, pk_a, pk_b, session_id, ts}, îl semnează -> alatura.
  A: vede că B s-a alăturat, semnează ACELAȘI mesaj -> confirma.
  Server: acceptă doar dacă ambele semnături sunt valide pe același mesaj, sesiunea nu a expirat,
          nonce-ul nu a mai fost folosit și A != B.
Orice altceva e respins și scris în jurnal cu INTALNIRE_RESPINSA_SEMNATURA.
"""
import json
import secrets
import time

from app import clock, crypto, db

SESIUNE_SECUNDE = 90          # QR-ul e valabil 90 s (timp pentru scanare și confirmare)
TIMP_MIN_INSCRIERE_MS = 1500  # poarta captcha: un formular completat sub 1,5 s e suspect

COD_ACCEPTAT = "INTALNIRE_ACCEPTATA"
COD_RESPINS = "INTALNIRE_RESPINSA_SEMNATURA"


class Eroare(Exception):
    """Cerere invalidă; mesajul e cel arătat utilizatorului."""


def _acum(acum):
    return time.time() if acum is None else acum


def _jwk(telefon_id: str) -> dict:
    t = db.get_telefon(telefon_id)
    if not t:
        raise Eroare("telefon necunoscut")
    return json.loads(t["pubkey_jwk"])


def amprenta(telefon_id: str) -> str:
    return crypto.amprenta_jwk(_jwk(telefon_id))


def mesaj(session_id: str, nonce: str, pk_a: str, pk_b: str, ts: str) -> bytes:
    return crypto.mesaj_canonic({"nonce": nonce, "pk_a": pk_a, "pk_b": pk_b,
                                 "session_id": session_id, "ts": ts})


def _respinge(a, b, motiv: str) -> None:
    zi = clock.zi_curenta()
    db.adauga_intalnire_respinsa(a, b, zi, motiv)
    db.log_decizie(COD_RESPINS, a or "?", f"{a} -> {b}: {motiv}", zi)
    raise Eroare(motiv)


# ---------- înscriere ----------

def inscriere(pubkey_jwk: dict, label: str, buletin: bool,
              capcana: str = "", durata_ms: int = 10_000) -> dict:
    """Creează telefonul. Poarta captcha (subțire): câmpul-capcană trebuie gol, iar formularul nu poate fi trimis instant."""
    if capcana:
        db.log_decizie("HONEYPOT_FILLED", label or "?", "câmpul ascuns a fost completat", clock.zi_curenta())
        raise Eroare("înscriere respinsă")
    if durata_ms < TIMP_MIN_INSCRIERE_MS:
        db.log_decizie("TOO_FAST", label or "?", f"formular completat în {durata_ms} ms", clock.zi_curenta())
        raise Eroare("înscriere respinsă, încearcă din nou")
    try:
        crypto.cheie_din_jwk(pubkey_jwk)
    except (ValueError, KeyError, TypeError):
        raise Eroare("cheie publică invalidă")
    jwk = {"kty": "EC", "crv": "P-256", "x": pubkey_jwk["x"], "y": pubkey_jwk["y"]}
    label = (label or "").strip()[:24] or "anonim"
    telefon_id = "d_" + secrets.token_hex(4)
    zi = clock.zi_curenta()
    db.adauga_telefon(telefon_id, jwk, label, buletin, zi)
    raspuns = {"telefon_id": telefon_id}
    if buletin:
        raspuns["token_buletin"] = crypto.emite_token_buletin(telefon_id)   # R2, SIMULAT
    db.log_decizie("INSCRIERE", telefon_id, f"{label}, buletin={'da' if buletin else 'nu (naș)'}", zi)
    return raspuns


# ---------- întâlnirea ----------

def start(telefon_id: str, acum: float | None = None) -> dict:
    pk_a = amprenta(telefon_id)
    # Cod scurt (8 caractere, fără litere ușor de confundat): QR rar, ușor de scanat și de tastat de mână.
    session_id = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(8))
    nonce = secrets.token_urlsafe(12)
    db.adauga_sesiune(session_id, telefon_id, nonce, _acum(acum))
    return {"session_id": session_id, "nonce": nonce, "pk_a": pk_a, "expira_in": SESIUNE_SECUNDE}


def _sesiune_valida(session_id: str, acum) -> dict:
    s = db.get_sesiune(session_id)
    if not s:
        raise Eroare("sesiune necunoscută")
    if _acum(acum) - s["ts"] > SESIUNE_SECUNDE:
        _respinge(s["a"], s["b"], "sesiune expirată")
    return s


def alatura(session_id: str, telefon_id_b: str, ts: str, sig_b: str, acum: float | None = None) -> dict:
    s = _sesiune_valida(session_id, acum)
    if s["stare"] != "astept":
        _respinge(s["a"], telefon_id_b, "sesiunea a fost deja folosită")
    if telefon_id_b == s["a"]:
        _respinge(s["a"], telefon_id_b, "un telefon nu se poate întâlni cu el însuși")
    m = mesaj(session_id, s["nonce"], amprenta(s["a"]), amprenta(telefon_id_b), ts)
    if not crypto.verifica(_jwk(telefon_id_b), m, sig_b):
        _respinge(s["a"], telefon_id_b, "semnătura lui B nu e validă")
    db.actualizeaza_sesiune(session_id, b=telefon_id_b, ts_mesaj=ts, sig_b=sig_b, stare="semnat_b")
    return {"ok": True, "stare": "semnat_b"}


def info_sesiune(session_id: str, acum: float | None = None) -> dict:
    """Ce află B după ce scanează codul scurt: nonce-ul și cheia lui A. Doar cât timp sesiunea așteaptă."""
    s = db.get_sesiune(session_id.strip().upper())
    if not s or s["stare"] != "astept" or _acum(acum) - s["ts"] > SESIUNE_SECUNDE:
        raise Eroare("cod invalid sau expirat; cere un QR nou")
    return {"session_id": s["session_id"], "nonce": s["nonce"], "pk_a": amprenta(s["a"]),
            "label_a": db.get_telefon(s["a"])["label"]}


def stare_sesiune(session_id: str) -> dict:
    s = db.get_sesiune(session_id)
    if not s:
        raise Eroare("sesiune necunoscută")
    r = {"stare": s["stare"]}
    if s["b"]:
        t = db.get_telefon(s["b"])
        r.update({"pk_b": amprenta(s["b"]), "ts": s["ts_mesaj"], "label_b": t["label"]})
    return r


def confirma(session_id: str, sig_a: str, acum: float | None = None) -> dict:
    s = _sesiune_valida(session_id, acum)
    if s["stare"] != "semnat_b":
        _respinge(s["a"], s["b"], "nu există o semnătură a lui B de confirmat")
    m = mesaj(session_id, s["nonce"], amprenta(s["a"]), amprenta(s["b"]), s["ts_mesaj"])
    if not crypto.verifica(_jwk(s["a"]), m, sig_a):
        _respinge(s["a"], s["b"], "semnătura lui A nu e validă")
    zi, ora = clock.zi_curenta(), clock.ora_curenta()
    db.adauga_intalnire(s["a"], s["b"], zi, ora, session_id, sig_a, s["sig_b"], s["nonce"])
    db.actualizeaza_sesiune(session_id, stare="acceptat")
    db.log_decizie(COD_ACCEPTAT, s["a"],
                   f"{s['a']} <-> {s['b']}, zi {zi} ora {ora}, nonce {s['nonce'][:6]}…, "
                   f"sig_a {sig_a[:8]}…, sig_b {s['sig_b'][:8]}…", zi)
    return {"ok": True, "stare": "acceptat", "zi": zi, "ora": ora}


def unilateral(a: str, b: str, sig_a: str) -> None:
    """Atacul cu semnătură unilaterală (scriptul Aylinei). Lipsește semnătura lui B, deci e respins mereu."""
    _respinge(a, b, f"lipsește semnătura lui {b}")


# ---------- profilul afișat pe telefon ----------

def profil(telefon_id: str) -> dict:
    t = db.get_telefon(telefon_id)
    if not t:
        raise Eroare("telefon necunoscut")
    v = db.toti_verificatii().get(telefon_id)
    if t["radacina"]:
        status = "deplin"
    elif v:
        status = v["nivel"]
    else:
        status = "gri"
    return {"telefon_id": telefon_id, "label": t["label"], "status": status, "radacina": bool(t["radacina"]),
            "buletin": bool(t["buletin"]), "nr_intalniri": db.numar_intalniri(telefon_id),
            "ultim_cod": db.ultimul_cod(telefon_id), "zi": clock.zi_curenta()}
EOF_APP_INTALNIRI_PY
cat > 'app/routers/phone.py' <<'EOF_APP_ROUTERS_PHONE_PY'
"""Rutele pentru telefon: /phone (pagina) și /api/* (înscriere, întâlnire, profil)."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import intalniri, rules_adapter

router = APIRouter()


class Inscriere(BaseModel):
    pubkey_jwk: dict
    label: str = ""
    buletin: bool = False
    website: str = ""      # câmpul-capcană (trebuie să rămână gol)
    durata_ms: int = 10_000


class Start(BaseModel):
    telefon_id: str


class Alatura(BaseModel):
    session_id: str
    telefon_id_b: str
    ts: str
    sig_b: str


class Confirma(BaseModel):
    session_id: str
    sig_a: str


class Unilateral(BaseModel):
    a: str
    b: str
    sig_a: str = ""


def _ruleaza(f, *args):
    try:
        return f(*args)
    except intalniri.Eroare as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/phone")
def pagina_telefon():
    return FileResponse("app/static/phone.html")


@router.post("/api/inscriere")
def api_inscriere(c: Inscriere):
    return _ruleaza(intalniri.inscriere, c.pubkey_jwk, c.label, c.buletin, c.website, c.durata_ms)


@router.post("/api/intalnire/start")
def api_start(c: Start):
    return _ruleaza(intalniri.start, c.telefon_id)


@router.post("/api/intalnire/alatura")
def api_alatura(c: Alatura):
    return _ruleaza(intalniri.alatura, c.session_id, c.telefon_id_b, c.ts, c.sig_b)


@router.get("/api/intalnire/{session_id}/info")
def api_info(session_id: str):
    return _ruleaza(intalniri.info_sesiune, session_id)


@router.get("/api/intalnire/{session_id}")
def api_stare(session_id: str):
    return _ruleaza(intalniri.stare_sesiune, session_id)


@router.post("/api/intalnire/confirma")
def api_confirma(c: Confirma):
    r = _ruleaza(intalniri.confirma, c.session_id, c.sig_a)
    rules_adapter.recalculeaza()          # statusurile se schimbă imediat după o întâlnire nouă
    return r


@router.post("/api/intalnire/unilateral")
def api_unilateral(c: Unilateral):
    return _ruleaza(intalniri.unilateral, c.a, c.b, c.sig_a)


@router.get("/api/profil/{telefon_id}")
def api_profil(telefon_id: str):
    return _ruleaza(intalniri.profil, telefon_id)
EOF_APP_ROUTERS_PHONE_PY
cat > 'app/static/phone.html' <<'EOF_APP_STATIC_PHONE_HTML'
<!doctype html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cele trei chei · telefon</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/html5-qrcode/2.3.8/html5-qrcode.min.js"></script>
<style>
  body { font-family: system-ui, sans-serif; margin: 0; padding: 16px; background: #111; color: #eee; max-width: 480px; margin: auto; }
  h1 { font-size: 20px; margin: 4px 0 12px; }
  .card { background: #1c1c1c; border: 1px solid #333; border-radius: 12px; padding: 14px; margin-bottom: 12px; }
  .status { font-size: 28px; font-weight: 600; text-align: center; padding: 18px; border-radius: 12px; }
  .gri { background: #555; } .partial { background: #b7791f; } .deplin { background: #2f855a; } .respins { background: #c53030; }
  button { width: 100%; font-size: 18px; padding: 14px; margin: 6px 0; border-radius: 10px; border: 0; background: #3b82f6; color: white; }
  button.sec { background: #333; }
  input[type=text] { width: 100%; font-size: 18px; padding: 10px; border-radius: 8px; border: 1px solid #444; background: #000; color: #eee; box-sizing: border-box; }
  .mic { color: #aaa; font-size: 14px; }
  .ascuns { position: absolute; left: -9999px; }
  #qr { background: white; padding: 12px; display: inline-block; border-radius: 8px; }
  #mesaj { min-height: 22px; font-size: 16px; }
  .ok { color: #68d391; } .err { color: #fc8181; }
  [hidden] { display: none !important; }
</style>
</head>
<body>
<h1>Cele trei chei</h1>

<div id="eroare-securitate" class="card err" hidden>
  Pagina trebuie deschisă prin HTTPS (tunel), altfel telefonul nu permite criptografia și camera.
</div>

<!-- Înscriere -->
<div id="ecran-inscriere" class="card" hidden>
  <p>Telefonul își face o cheie secretă, care nu-l părăsește niciodată.</p>
  <input id="label" type="text" placeholder="Numele tău (scurt)" maxlength="24">
  <input id="website" class="ascuns" type="text" tabindex="-1" autocomplete="off" aria-hidden="true">
  <p><label><input id="buletin" type="checkbox"> Am buletin cu cip <span class="mic">(simulat în demo)</span></label></p>
  <button id="btn-inscriere">Intră în rețea</button>
</div>

<!-- Ecranul principal -->
<div id="ecran-principal" hidden>
  <div class="card">
    <div id="status" class="status gri">gri</div>
    <p class="mic" style="text-align:center;margin:8px 0 0">
      <span id="nume"></span> · <span id="nr">0</span> întâlniri · ziua <span id="zi">0</span><br>
      <span id="cod"></span>
    </p>
  </div>

  <div class="card">
    <button id="btn-qr">Arată QR</button>
    <button id="btn-scan" class="sec">Scanează QR</button>
    <div id="mesaj"></div>
    <div id="zona-qr" hidden style="text-align:center;margin-top:10px">
      <div id="qr"></div>
      <div class="mic" style="margin-top:8px">sau tastează codul pe celălalt telefon:</div>
      <div id="cod-scurt" style="font-size:34px;font-weight:700;letter-spacing:4px;font-family:ui-monospace,monospace"></div>
    </div>
    <div id="zona-scan" hidden style="margin-top:10px"><div id="cititor"></div></div>
    <details style="margin-top:8px"><summary class="mic">Nu se scanează? Tastează codul de sub QR</summary>
      <input id="qr-text" type="text" placeholder="ex. K7MP3QXA" maxlength="8" autocapitalize="characters" autocomplete="off">
      <button id="btn-qr-text" class="sec">Trimite codul</button>
    </details>
  </div>

  <button id="btn-reset" class="sec mic">Șterge identitatea de pe acest telefon</button>
</div>

<script src="/static/phone.js"></script>
</body>
</html>
EOF_APP_STATIC_PHONE_HTML
cat > 'app/static/phone.js' <<'EOF_APP_STATIC_PHONE_JS'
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

$("btn-reset").onclick = async () => {
  if (!confirm("Ștergi cheia de pe acest telefon? Vei apărea ca un telefon nou.")) return;
  await idbClear(); location.reload();
};

init();
EOF_APP_STATIC_PHONE_JS
cat > 'tests/test_justin_intalniri.py' <<'EOF_TESTS_TEST_JUSTIN_INTALNIRI_PY'
"""Întâlnirea prin QR, testată cu un „telefon” Python care semnează exact ca browserul."""
import pytest

from app import crypto, db, intalniri


class Telefon:
    def __init__(self, label, buletin=True):
        self.cheie = crypto.cheie_noua()
        self.jwk = crypto.jwk_din_cheie(self.cheie.public_key())
        r = intalniri.inscriere(self.jwk, label, buletin)
        self.id = r["telefon_id"]
        self.pk = crypto.amprenta_jwk(self.jwk)

    def semneaza(self, s, pk_a, pk_b, ts):
        return crypto.semneaza(self.cheie, intalniri.mesaj(s["session_id"], s["nonce"], pk_a, pk_b, ts))


def intalnire(a, b, ts="1700000000000"):
    s = intalniri.start(a.id, acum=1000.0)
    intalniri.alatura(s["session_id"], b.id, ts, b.semneaza(s, a.pk, b.pk, ts), acum=1010.0)
    st = intalniri.stare_sesiune(s["session_id"])
    return s, intalniri.confirma(s["session_id"], a.semneaza(s, s["pk_a"], st["pk_b"], st["ts"]), acum=1020.0)


def test_intalnire_valida_e_acceptata():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    _, r = intalnire(a, b)
    assert r["stare"] == "acceptat"
    assert len(db.toate_intalnirile()) == 1
    assert db.ultimele_decizii()[0]["cod"] == intalniri.COD_ACCEPTAT
    assert intalniri.profil(a.id)["nr_intalniri"] == 1


def test_semnatura_lui_b_falsa_e_respinsa():
    a, b, c = Telefon("Ana"), Telefon("Bogdan"), Telefon("Cosmin")
    s = intalniri.start(a.id, acum=1000.0)
    sig_falsa = c.semneaza(s, a.pk, b.pk, "1")          # C semnează în numele lui B
    with pytest.raises(intalniri.Eroare):
        intalniri.alatura(s["session_id"], b.id, "1", sig_falsa, acum=1001.0)
    assert db.toate_intalnirile() == []
    assert db.ultimele_decizii()[0]["cod"] == intalniri.COD_RESPINS


def test_semnatura_lui_a_pe_alt_mesaj_e_respinsa():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    s = intalniri.start(a.id, acum=1000.0)
    intalniri.alatura(s["session_id"], b.id, "5", b.semneaza(s, a.pk, b.pk, "5"), acum=1001.0)
    with pytest.raises(intalniri.Eroare):
        intalniri.confirma(s["session_id"], a.semneaza(s, a.pk, b.pk, "6"), acum=1002.0)   # alt ts
    assert db.toate_intalnirile() == []


def test_sesiunea_nu_se_poate_folosi_de_doua_ori():
    a, b, c = Telefon("Ana"), Telefon("Bogdan"), Telefon("Cosmin")
    s, _ = intalnire(a, b)
    with pytest.raises(intalniri.Eroare):
        intalniri.alatura(s["session_id"], c.id, "9", c.semneaza(s, a.pk, c.pk, "9"), acum=1030.0)
    assert len(db.toate_intalnirile()) == 1


def test_sesiunea_expirata_e_respinsa():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    s = intalniri.start(a.id, acum=1000.0)
    with pytest.raises(intalniri.Eroare):
        intalniri.alatura(s["session_id"], b.id, "1", b.semneaza(s, a.pk, b.pk, "1"),
                          acum=1000.0 + intalniri.SESIUNE_SECUNDE + 1)


def test_nu_te_poti_intalni_cu_tine():
    a = Telefon("Ana")
    s = intalniri.start(a.id, acum=1000.0)
    with pytest.raises(intalniri.Eroare):
        intalniri.alatura(s["session_id"], a.id, "1", a.semneaza(s, a.pk, a.pk, "1"), acum=1001.0)


def test_atacul_unilateral_e_mereu_respins():
    a, b = Telefon("Bot"), Telefon("Aylin")
    with pytest.raises(intalniri.Eroare):
        intalniri.unilateral(a.id, b.id, "orice")
    assert db.intalniri_respinse()[0]["a"] == a.id
    assert db.ultimele_decizii()[0]["cod"] == intalniri.COD_RESPINS


def test_poarta_captcha():
    k = crypto.jwk_din_cheie(crypto.cheie_noua().public_key())
    with pytest.raises(intalniri.Eroare):
        intalniri.inscriere(k, "bot", True, capcana="http://spam")
    with pytest.raises(intalniri.Eroare):
        intalniri.inscriere(k, "bot", True, durata_ms=200)
    assert db.ultimele_decizii()[0]["cod"] == "TOO_FAST"


def test_buletin_simulat_si_nas():
    cu = intalniri.inscriere(crypto.jwk_din_cheie(crypto.cheie_noua().public_key()), "Ana", True)
    fara = intalniri.inscriere(crypto.jwk_din_cheie(crypto.cheie_noua().public_key()), "Radu", False)
    assert crypto.verifica_token_buletin(cu["token_buletin"], cu["telefon_id"])
    assert "token_buletin" not in fara


def test_mesajul_e_identic_cu_cel_din_browser():
    # phone.js construiește: chei sortate, fără spații, valori șir
    m = intalniri.mesaj("sid", "n", "xa.ya", "xb.yb", "123")
    assert m == b'{"nonce":"n","pk_a":"xa.ya","pk_b":"xb.yb","session_id":"sid","ts":"123"}'


def test_cod_scurt_si_info_pentru_b():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    s = intalniri.start(a.id, acum=1000.0)
    assert len(s["session_id"]) == 8 and s["session_id"].isupper()
    info = intalniri.info_sesiune(s["session_id"].lower(), acum=1001.0)   # tastat cu litere mici
    assert info["pk_a"] == a.pk and info["nonce"] == s["nonce"] and info["label_a"] == "Ana"
    ts = "42"
    intalniri.alatura(info["session_id"], b.id, ts, b.semneaza(s, info["pk_a"], b.pk, ts), acum=1002.0)
    with pytest.raises(intalniri.Eroare):          # după ce B s-a alăturat, codul nu mai e valabil
        intalniri.info_sesiune(s["session_id"], acum=1003.0)
EOF_TESTS_TEST_JUSTIN_INTALNIRI_PY
echo "Gata: QR scurt. Ruleaza: pytest -q (trebuie 33 passed), apoi reporneste serverul."
