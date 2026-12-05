"""Aplicația FastAPI. Fiecare membru al echipei își adaugă routerul aici, într-o singură linie."""
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import clock, db
from app.routers import phone

app = FastAPI(title="Hackathon 2080 · Cele trei chei")
app.include_router(phone.router)          # Justin: /phone și /api/*


@app.on_event("startup")
def pornire() -> None:
    db.init_db()
    clock.zi_curenta()   # fixează START la prima pornire


@app.get("/health")
def health():
    return {"ok": True, "zi": clock.zi_curenta(), "ora": clock.ora_curenta()}

from fastapi.responses import RedirectResponse

@app.get("/")
def acasa():
    return RedirectResponse("/phone")

app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Routerele se adaugă pe măsură ce sunt gata:
# from app.routers import phone, admin      # Justin
# from app.routers import sim               # Tibi
# from app.routers import demo              # Aylin
# app.include_router(phone.router); app.include_router(admin.router)
# app.include_router(sim.router); app.include_router(demo.router)
