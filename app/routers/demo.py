"""Aylin: pagina /demo (graful live pentru juriu) si datele false pentru /demo?mock=1.

Justin include routerul in app/main.py:
    from app.routers import demo
    app.include_router(demo.router)

Pagina citeste, din browser:
  - /sim/replay/meta si /sim/replay/{zi}   (Tibi, contractul 3)
  - /graf.json                             (Justin, contractul 2)
  - /admin/decizii.json                    (Justin, contractul 4)
Cu ?mock=1 citeste in loc fisierele din app/static/mock/, servite de acest router la /demo/mock/<fisier>,
deci merge fara backend-ul celorlalti si fara ca main.py sa monteze /static.
"""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter()
STATIC = Path(__file__).resolve().parent.parent / "static"
MOCK = STATIC / "mock"


@router.get("/demo", include_in_schema=False)
def demo_page():
    return FileResponse(STATIC / "demo.html", media_type="text/html")


@router.get("/demo/sala", include_in_schema=False)
def demo_sala_page():
    # aceeasi pagina ca /demo, dar in vederea „Sala · live” (datele din sala, din /graf.json)
    return FileResponse(STATIC / "demo.html", media_type="text/html")


@router.get("/demo/mock/{name}", include_in_schema=False)
def demo_mock(name: str):
    # doar fisiere .json direct din app/static/mock/, fara subfoldere
    if "/" in name or "\\" in name or not name.endswith(".json"):
        raise HTTPException(status_code=404)
    path = MOCK / name
    if not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="application/json")
