# Aici pornește aplicația. Fiecare din echipă își leagă paginile într-o singură linie:
# Justin (/phone, /admin, /prezentare, /site), Tibi (/sim, atestarea), Aylin (/demo).

import asyncio

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import clock, db, rules_adapter
from app.routers import admin, phone

app = FastAPI(title="Hackathon 2080 · Cele trei chei")
app.include_router(phone.router)          # Justin: /phone și /api/*
app.include_router(admin.router)          # Justin: /admin, /admin/decizii.json, /graf.json
from app import atestare_legatura; atestare_legatura.monteaza(app)   # Tibi: /atestare, /verifica (doar cu ATESTARE=1)
from app.routers import sim;  app.include_router(sim.router)     # Tibi: /sim/*
from app.routers import demo; app.include_router(demo.router)    # Aylin: /demo


# La pornire: pregătim baza de date, fixăm ceasul și pornim bucla care recalculează regulile în fundal.
@app.on_event("startup")
async def pornire() -> None:
    db.init_db()
    clock.zi_curenta()                               # fixează START la prima pornire
    asyncio.create_task(rules_adapter.bucla_fundal())
    print(f"[reguli] motor: {rules_adapter.MOTOR}")


# Cine intră pe adresa simplă ajunge direct la pagina de telefon.
@app.get("/")
def acasa():
    return RedirectResponse("/phone")


# Verificare rapidă că serverul merge: ziua, ora, ce motor rulează și cât durează o recalculare.
@app.get("/health")
def health():
    return {"ok": True, "zi": clock.zi_curenta(), "ora": clock.ora_curenta(), "motor": rules_adapter.MOTOR,
            "recalcul_ms": round(rules_adapter.ultima_durata_ms)}


app.mount("/static", StaticFiles(directory="app/static"), name="static")
