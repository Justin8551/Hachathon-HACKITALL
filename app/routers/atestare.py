"""Rutele atestării pentru site-uri. Se montează doar dacă ATESTARE=1 (vezi README / .env.example).

    from app.routers.atestare import construieste_router
    app.include_router(construieste_router(serviciu))

Rutele:
    POST /atestare                        telefonul cere atestarea semnată pentru un site
    GET  /.well-known/esti-uman.json      cheile publice ale serverului (JWK), citite de site-uri
    POST /verifica                        opțional: site-ul trimite atestarea și primește valid / invalid
"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse


def construieste_router(serviciu) -> APIRouter:
    router = APIRouter(tags=["atestare"])

    async def _json(cerere: Request):
        try:
            return await cerere.json()
        except Exception:
            return None

    def _raspuns(rezultat):
        cod, corp = rezultat
        return JSONResponse(corp, status_code=cod, headers={"Cache-Control": "no-store"})

    @router.post("/atestare")
    async def cere(cerere: Request):
        return _raspuns(serviciu.cere(await _json(cerere)))

    @router.get("/.well-known/esti-uman.json")
    def chei():
        return _raspuns(serviciu.chei())

    @router.post("/verifica")
    async def verifica(cerere: Request):
        return _raspuns(serviciu.verifica(await _json(cerere)))

    return router
