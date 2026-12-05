"""Rutele pentru telefon: /phone (pagina) și /api/* (înscriere, întâlnire, profil)."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import intalniri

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


@router.get("/api/intalnire/{session_id}")
def api_stare(session_id: str):
    return _ruleaza(intalniri.stare_sesiune, session_id)


@router.post("/api/intalnire/confirma")
def api_confirma(c: Confirma):
    return _ruleaza(intalniri.confirma, c.session_id, c.sig_a)


@router.post("/api/intalnire/unilateral")
def api_unilateral(c: Unilateral):
    return _ruleaza(intalniri.unilateral, c.a, c.b, c.sig_a)


@router.get("/api/profil/{telefon_id}")
def api_profil(telefon_id: str):
    return _ruleaza(intalniri.profil, telefon_id)
