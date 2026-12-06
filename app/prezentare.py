# Datele pentru /prezentare (proiectorul din sală): cifre, evenimente scrise pe înțeles
# și linkul tunelului pentru QR, chiar dacă pagina e deschisă pe localhost.

import json
import os
import re
import time
import urllib.request

from app import clock, db, graf, provocare, rules_adapter

_ID = re.compile(r"\bd_[0-9a-f]{8}\b")

# cod -> (tip pentru culoare, propoziția; {X} = subiectul, {D} = detaliile cu id-urile traduse în nume)
FRAZE = {
    "INSCRIERE": ("info", "{X} a intrat în rețea"),
    "INTALNIRE_ACCEPTATA": ("bun", "Întâlnire semnată de amândoi: {PERECHE}"),
    "INTALNIRE_RESPINSA_SEMNATURA": ("rau", "Întâlnire falsă respinsă: {D}"),
    "INTALNIRE_BLOCATA_RESPINS": ("rau", "Blocat: {D}"),
    "HONEYPOT_FILLED": ("rau", "Bot oprit la intrare (a completat câmpul ascuns)"),
    "TOO_FAST": ("rau", "Bot oprit la intrare (formular completat prea repede)"),
    "RADACINA": ("bun", "{X} e verificat complet (gov): față în față cu echipa"),
    "VERIFICAT_PARTIAL_PROBA": ("bun", "{X} e verificat: 2 martori au garantat pentru el"),
    "VERIFICAT_DEPLIN": ("bun", "{X} e verificat complet"),
    "ASTEAPTA_NASI": ("info", "{X} așteaptă nașii (fără buletin: 3 zile cu fiecare martor)"),
    "ASTEAPTA_BUGET": ("info", "{X} așteaptă: martorii și-au folosit garanțiile luna asta"),
    "PROVOCARE_PORNITA": ("alerta", "Provocare: {GRUP} — un om sau mai mulți? 60 de secunde"),
    "PROVOCARE_TRECUTA": ("bun", "{GRUP}: oameni diferiți, confirmați în același minut"),
    "PROVOCARE_ESUATA": ("rau", "{GRUP}: același corp. Rămâne o singură identitate"),
    "RESPINS_PROVOCARE": ("rau", "{X} respins: a doua identitate a aceluiași om"),
    "DELEGARE_SEMNATA": ("info", "{X} răspunde acum pentru un agent AI"),
    "DELEGARE_ACCEPTATA": ("bun", "Agent AI: {D}"),
    "DELEGARE_INVALIDA": ("rau", "Agent AI oprit: {D}"),
    "NAS_GARANTIE": ("bun", "Naș: {D}"),
    "NAS_AMANAT": ("info", "Naș: {D}"),
    "NAS_CERERE": ("info", "{D}"),
    "VERIFICARE_SITE_ACCEPTATA": ("bun", "{X} a dovedit că e om pe {SITE}, fără CAPTCHA"),
    "VERIFICARE_SITE_REFUZATA": ("info", "{X} a refuzat verificarea cerută de {SITE}"),
    "BILET_VANDUT": ("bun", "{SITE}: un bilet pentru un om verificat (un om = un bilet)"),
}
CODURI_BOTI = ("HONEYPOT_FILLED", "TOO_FAST")


# Punem numele oamenilor în locul id-urilor, ca textul să se citească de pe proiector.
def _nume(etichete: dict, text: str) -> str:
    return _ID.sub(lambda m: etichete.get(m.group(0), m.group(0)), text or "")


# Transformăm o linie din jurnal într-o propoziție pentru oameni.
def _fraza(d: dict, etichete: dict):
    if d["cod"] not in FRAZE:
        return None
    tip, sablon = FRAZE[d["cod"]]
    ids = _ID.findall(d.get("detalii") or "")
    pereche = " și ".join(etichete.get(i, i) for i in ids[:2])
    grup = " și ".join(etichete.get(i, i) for i in (d.get("subiect") or "").split(","))
    detalii = _nume(etichete, d.get("detalii") or "")
    detalii = re.sub(r"[„”\"]", "", detalii)
    text = (sablon.replace("{X}", _nume(etichete, d.get("subiect") or ""))
            .replace("{SITE}", (d.get("detalii") or "").split(":")[0])
            .replace("{PERECHE}", pereche).replace("{GRUP}", grup).replace("{D}", detalii))
    return {"tip": tip, "text": text, "ora": (d.get("ts") or "")[11:19]}


def evenimente(n: int = 8) -> list:
    """Ultimele evenimente, ca propoziții; repetările la rând (agentul votează la 3 s) se strâng în „×N”."""
    etichete = {t["id"]: t["label"] or t["id"] for t in db.toate_telefoanele()}
    rez = []
    for d in db.ultimele_decizii(120):
        f = _fraza(d, etichete)
        if not f:
            continue
        if rez and rez[-1]["text"] == f["text"]:
            rez[-1]["n"] += 1
            continue
        rez.append({**f, "n": 1})
        if len(rez) >= n:
            break
    return rez


# Toate cifrele pentru proiector: oameni, verificați, provocări, agenți și ultimele evenimente.
def date(acum: float | None = None) -> dict:
    acum = time.time() if acum is None else acum
    telefoane = db.toate_telefoanele()
    verif = db.toti_verificatii()
    etichete = {t["id"]: t["label"] or t["id"] for t in telefoane}
    st = {"gri": 0, "partial": 0, "deplin": 0, "respins": 0}
    for t in telefoane:
        s = graf.status_telefon(t, verif)
        st[s if s in st else "gri"] += 1
    tot = db.numara_tot()
    c = tot["coduri"]
    active = [{"grup": [etichete.get(x, x) for x in p["grup"]], "ids": p["grup"], "secunde": max(0, int(p["termen"] - acum))}
              for p in db.provocari("activa")]
    return {
        "zi": clock.zi_curenta(), "ora": clock.ora_curenta(), "motor": rules_adapter.MOTOR,
        "oameni": len(telefoane), "status": st,
        "verificati": st["partial"] + st["deplin"],
        "intalniri": tot["intalniri"],
        "intalniri_false": tot["intalniri_respinse"],
        "boti_opriti": sum(c.get(k, 0) for k in CODURI_BOTI),
        "provocari": {"trecute": c.get("PROVOCARE_TRECUTA", 0), "esuate": c.get("PROVOCARE_ESUATA", 0),
                      "active": active},
        "agenti": {"delegari": tot["delegari"], "actiuni": c.get("DELEGARE_ACCEPTATA", 0),
                   "oprite": c.get("DELEGARE_INVALIDA", 0)},
        "provocari_automate": provocare.auto_activ(),
        "evenimente": evenimente(),
    }


# ---------- linkul public pentru QR (tunelul), chiar dacă pagina e deschisă pe localhost ----------

_ultimul_tunel = {"url": None}
_cache_cloudflared = {"t": 0.0, "url": None}


def tine_minte_gazda(gazda: str, proto: str) -> None:
    """Cheamă-l la fiecare cerere: dacă vine prin tunel, ținem minte adresa (rezervă)."""
    if gazda and gazda.endswith(".trycloudflare.com"):
        _ultimul_tunel["url"] = f"https://{gazda}"


def _din_cloudflared() -> str | None:
    """cloudflared (tunelul rapid) își spune adresa pe portul de metrici local: /quicktunnel -> {"hostname": ...}."""
    acum = time.time()
    if acum - _cache_cloudflared["t"] < 15:
        return _cache_cloudflared["url"]
    url = None
    for port in range(20241, 20246):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/quicktunnel", timeout=0.3) as r:
                h = json.loads(r.read()).get("hostname")
                if h:
                    url = f"https://{h}"
                    break
        except Exception:
            continue
    _cache_cloudflared.update(t=acum, url=url)
    return url


def link_public(gazda_cererii: str = "", proto: str = "http") -> dict:
    """Linkul de pus în QR. Ordinea: PUBLIC_URL din .env, cloudflared, ultimul tunel văzut, adresa cererii."""
    manual = os.environ.get("PUBLIC_URL", "").strip().rstrip("/")
    if manual:
        return {"url": manual + "/phone", "sursa": "PUBLIC_URL din .env"}
    if gazda_cererii.endswith(".trycloudflare.com"):
        return {"url": f"https://{gazda_cererii}/phone", "sursa": "tunel"}
    cf = _din_cloudflared()
    if cf:
        return {"url": cf + "/phone", "sursa": "cloudflared"}
    if _ultimul_tunel["url"]:
        return {"url": _ultimul_tunel["url"] + "/phone", "sursa": "ultimul tunel văzut"}
    return {"url": f"{proto}://{gazda_cererii}/phone", "sursa": "local (pornește tunelul!)"}
