"""Rutele pentru telefon: /phone (pagina) și /api/* (înscriere, întâlnire, profil)."""
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import ciocnire, delegare, intalniri, nas, provocare, rules_adapter, verificare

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


class Atingere(BaseModel):
    telefon_id: str
    t_lovire: float | None = None     # momentul șocului, în ms, deja în timpul serverului (GET /api/timp)


class SemnaturaAtingere(BaseModel):
    session_id: str
    telefon_id: str
    sig: str


class CerereAgent(BaseModel):
    agent_jwk: dict
    scop: list[str]


class Delegare(BaseModel):
    telefon_id: str
    cod: str
    expira: str
    sig: str


class ActiuneAgent(BaseModel):
    agent: str          # amprenta cheii agentului: "x.y"
    actiune: str
    ts: str             # milisecunde, ca șir
    sig: str


class CerereVerificare(BaseModel):
    site: str
    scop: str = ""
    site_id: str = ""      # domeniul site-ului, pentru atestarea semnată


class RaspunsVerificare(BaseModel):
    cod: str
    telefon_id: str
    raspuns: str        # "da" sau "nu"
    sig: str            # semnătura telefonului pe {cod, raspuns, site}


class CerereNas(BaseModel):
    fin: str
    nas: str


class RaspunsNas(BaseModel):
    cerere: int
    nas: str
    raspuns: str        # "garantez" sau "asteapta"
    sig: str            # semnătura nașului pe {cerere, fin, nas, raspuns}


class Unilateral(BaseModel):
    a: str
    b: str
    sig_a: str = ""


def _ruleaza(f, *args):
    try:
        return f(*args)
    except (intalniri.Eroare, delegare.Eroare, verificare.Eroare, nas.Eroare, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/phone")
def pagina_telefon(request: Request):
    from app import prezentare
    prezentare.tine_minte_gazda(request.headers.get("host", ""), "https")   # rezervă pentru QR-ul din /prezentare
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
    rules_adapter.cere_recalculare()      # statusurile se schimbă în cel mult o secundă (în fundal)
    return r


@router.get("/api/timp")
def api_timp():
    """Ora serverului, în ms: telefoanele își sincronizează ceasul ca să trimită momentul exact al șocului."""
    return {"t": time.time() * 1000}


@router.post("/api/ciocnire")
def api_atinge(c: Atingere):
    return _ruleaza(lambda: ciocnire.atinge(c.telefon_id, t_lovire_ms=c.t_lovire))


@router.get("/api/ciocnire/{atingere_id}")
def api_stare_atingere(atingere_id: str):
    return _ruleaza(ciocnire.stare, atingere_id)


@router.post("/api/ciocnire/semneaza")
def api_semneaza_atingere(c: SemnaturaAtingere):
    r = _ruleaza(ciocnire.semneaza, c.session_id, c.telefon_id, c.sig)
    if r.get("stare") == "acceptat":
        rules_adapter.cere_recalculare()
    return r


@router.post("/api/intalnire/unilateral")
def api_unilateral(c: Unilateral):
    return _ruleaza(intalniri.unilateral, c.a, c.b, c.sig_a)


@router.get("/api/profil/{telefon_id}")
def api_profil(telefon_id: str):
    return _ruleaza(intalniri.profil, telefon_id)     # provocările se închid în fundal (rules_adapter)


# ---------- Pasul 7: delegarea pentru agenți ----------

@router.post("/api/agent/cerere")
def api_cerere_agent(c: CerereAgent):
    return _ruleaza(delegare.cerere, c.agent_jwk, c.scop)


@router.get("/api/agent/cerere/{cod}")
def api_vezi_cerere(cod: str):
    return _ruleaza(delegare.vezi_cerere, cod)


@router.post("/api/delegare")
def api_delegare(c: Delegare):
    return _ruleaza(delegare.semneaza, c.telefon_id, c.cod, c.expira, c.sig)


@router.post("/agent/actiune")
def api_actiune_agent(c: ActiuneAgent):
    try:
        return delegare.actiune(c.agent, c.actiune, c.ts, c.sig)
    except delegare.Eroare as e:
        raise HTTPException(status_code=403, detail=str(e))



# ---------- „Dovedește că ești om” pentru un site (în locul CAPTCHA-ului); site-ul demo e pe /site ----------

@router.get("/site")
def pagina_site():
    return FileResponse("app/static/site.html")


@router.post("/api/verificare/cerere")
def api_verificare_cerere(c: CerereVerificare):
    return _ruleaza(lambda: verificare.cerere(c.site, c.scop, site_id=c.site_id))


@router.get("/api/verificare/{cod}/rezultat")
def api_verificare_rezultat_telefon(cod: str):
    return _ruleaza(verificare.rezultat_pentru_telefon, cod)


@router.get("/api/verificare/{cod}/info")
def api_verificare_info(cod: str):
    return _ruleaza(verificare.vezi, cod)


@router.post("/api/verificare/raspuns")
def api_verificare_raspuns(c: RaspunsVerificare):
    return _ruleaza(verificare.raspunde, c.cod, c.telefon_id, c.raspuns, c.sig)


@router.get("/api/verificare/{cod}")
def api_verificare_rezultat(cod: str):
    return _ruleaza(verificare.rezultat, cod)


@router.post("/api/verificare/{cod}/bilet")
def api_verificare_bilet(cod: str):
    return _ruleaza(verificare.cumpara_bilet, cod)



# ---------- Garanția de naș (om nou fără buletin): nașul garantează de acum sau lasă regula de 3 zile ----------

@router.get("/api/nas/posibili/{telefon_id}")
def api_nas_posibili(telefon_id: str):
    return _ruleaza(nas.posibili, telefon_id)


@router.post("/api/nas/cerere")
def api_nas_cerere(c: CerereNas):
    return _ruleaza(nas.cere, c.fin, c.nas)


@router.post("/api/nas/raspuns")
def api_nas_raspuns(c: RaspunsNas):
    r = _ruleaza(nas.raspunde, c.cerere, c.nas, c.raspuns, c.sig)
    rules_adapter.cere_recalculare()
    return r
