"""Replay-ul orașului simulat (contractul 3): GET /sim/replay/meta și GET /sim/replay/{zi}.

Fișierele vin din sim/replay/, generate o singură dată cu: DAYS=21 PROBA=14 python3 sim/export_replay.py
"""
import json
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/sim", tags=["sim"])
REPLAY = Path(__file__).resolve().parents[2] / "sim" / "replay"


@lru_cache(maxsize=None)
def _citeste(nume: str) -> dict:
    cale = REPLAY / nume
    if not cale.exists():
        raise HTTPException(status_code=404, detail=f"lipsește {nume}; rulează sim/export_replay.py")
    return json.loads(cale.read_text(encoding="utf-8"))


@router.get("/replay/meta")
def replay_meta():
    return _citeste("meta.json")


@router.get("/replay/{zi}")
def replay_zi(zi: int):
    zile = _citeste("meta.json")["zile"]
    if not 1 <= zi <= zile:
        raise HTTPException(status_code=404, detail=f"ziua trebuie să fie între 1 și {zile}")
    return _citeste(f"ziua_{zi:02d}.json")
