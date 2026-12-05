"""Delegarea pentru agenți AI (propusă în document, aici live).

1. Agentul își face o cheie și cere o delegare: POST /api/agent/cerere {agent_jwk, scop} -> cod de 6 caractere.
2. Omul (cu încredere DEPLINĂ) tastează codul pe telefon, vede ce cere agentul și semnează delegarea:
   mesaj canonic {agent, cod, expira, om, scop}.
3. Agentul face o acțiune: POST /agent/actiune {agent (amprenta), actiune, ts, sig}, semnată cu cheia lui
   pe mesajul canonic {actiune, agent, ts}.
   Acceptată doar dacă: semnătura agentului e validă, ts e proaspăt (60 s) și nefolosit, există o delegare
   validă și neexpirată de la un om care E ÎNCĂ „deplin” ACUM (decizia 2: verificare pe loc la acțiuni
   importante), iar acțiunea e în scop. Altfel DELEGARE_INVALIDA.
"""
import json
import secrets
import time

from app import clock, crypto, db, graf

CERERE_SECUNDE = 300
TS_FEREASTRA = 60.0
_cereri: dict = {}          # cod -> {agent_jwk, scop, t}
_ts_folosite: set = set()   # (agent, ts) — protecție împotriva reluării


class Eroare(Exception):
    pass


def _status_acum(om: str) -> str:
    t = db.get_telefon(om)
    return graf.status_telefon(t, db.toti_verificatii()) if t else "necunoscut"


def cerere(agent_jwk: dict, scop: list, acum: float | None = None) -> dict:
    acum = time.time() if acum is None else acum
    try:
        crypto.cheie_din_jwk(agent_jwk)
    except (ValueError, KeyError, TypeError):
        raise Eroare("cheia agentului e invalidă")
    scop = sorted({s.strip() for s in scop if s.strip()})
    if not scop:
        raise Eroare("agentul trebuie să spună ce vrea să facă")
    cod = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(6))
    _cereri[cod] = {"agent_jwk": {k: agent_jwk[k] for k in ("kty", "crv", "x", "y")}, "scop": scop, "t": acum}
    return {"cod": cod, "agent": crypto.amprenta_jwk(agent_jwk)}


def vezi_cerere(cod: str, acum: float | None = None) -> dict:
    acum = time.time() if acum is None else acum
    c = _cereri.get(cod.strip().upper())
    if not c or acum - c["t"] > CERERE_SECUNDE:
        raise Eroare("cod de agent invalid sau expirat")
    return {"agent": crypto.amprenta_jwk(c["agent_jwk"]), "scop": ",".join(c["scop"])}


def mesaj_delegare(om_pk: str, agent: str, cod: str, scop: str, expira: str) -> bytes:
    return crypto.mesaj_canonic({"agent": agent, "cod": cod, "expira": expira, "om": om_pk, "scop": scop})


def semneaza(om: str, cod: str, expira: str, sig: str) -> dict:
    cod = cod.strip().upper()
    c = _cereri.get(cod)
    if not c:
        raise Eroare("cod de agent invalid sau expirat")
    t = db.get_telefon(om)
    if not t:
        raise Eroare("telefon necunoscut")
    if _status_acum(om) != "deplin":
        db.log_decizie("DELEGARE_INVALIDA", om, "doar un om cu încredere deplină poate delega un agent", clock.zi_curenta())
        raise Eroare("ai nevoie de încredere deplină ca să delegi un agent")
    try:
        exp = float(expira)
    except ValueError:
        raise Eroare("expirare invalidă")
    if not (time.time() < exp <= time.time() + 86400):
        raise Eroare("delegarea poate dura cel mult o zi reală")
    om_jwk = json.loads(t["pubkey_jwk"])
    scop = ",".join(c["scop"])
    agent = crypto.amprenta_jwk(c["agent_jwk"])
    if not crypto.verifica(om_jwk, mesaj_delegare(crypto.amprenta_jwk(om_jwk), agent, cod, scop, expira), sig):
        raise Eroare("semnătura delegării nu e validă")
    db.adauga_delegare(om, c["agent_jwk"], scop, exp, sig)
    del _cereri[cod]
    db.log_decizie("DELEGARE_SEMNATA", om, f"agentul {agent[:10]}… poate: {scop}", clock.zi_curenta())
    return {"ok": True, "agent": agent, "scop": scop}


def mesaj_actiune(agent: str, actiune: str, ts: str) -> bytes:
    return crypto.mesaj_canonic({"actiune": actiune, "agent": agent, "ts": ts})


def actiune(agent: str, actiune_: str, ts: str, sig: str, acum: float | None = None) -> dict:
    acum = time.time() if acum is None else acum
    zi = clock.zi_curenta()

    def respinge(motiv):
        db.log_decizie("DELEGARE_INVALIDA", agent[:12] + "…", f"„{actiune_}”: {motiv}", zi)
        raise Eroare(motiv)

    delegari = db.delegari_agent(agent)
    if not delegari:
        respinge("niciun om verificat nu răspunde pentru acest agent")
    d = delegari[0]
    if not crypto.verifica(d["agent_jwk"], mesaj_actiune(agent, actiune_, ts), sig):
        respinge("semnătura agentului nu e validă")
    try:
        t_ms = float(ts) / 1000
    except ValueError:
        respinge("ts invalid")
    if abs(acum - t_ms) > TS_FEREASTRA or (agent, ts) in _ts_folosite:
        respinge("cerere veche sau reluată")
    valide = [x for x in delegari if x["expira"] > acum and actiune_ in x["scop"].split(",")]
    if not valide:
        respinge("acțiunea nu e permisă de nicio delegare valabilă")
    om = valide[0]["om"]
    if _status_acum(om) != "deplin":
        respinge(f"omul care răspunde ({om}) nu mai are încredere deplină")
    _ts_folosite.add((agent, ts))
    db.log_decizie("DELEGARE_ACCEPTATA", agent[:12] + "…", f"„{actiune_}” în numele lui {om}", zi)
    return {"ok": True, "actiune": actiune_, "in_numele": om, "label": db.get_telefon(om)["label"]}


def reseteaza() -> None:
    _cereri.clear()
    _ts_folosite.clear()
