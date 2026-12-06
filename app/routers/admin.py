"""/admin (pagina), /admin/decizii.json, /graf.json și acțiunile adminului (protejate cu ADMIN_TOKEN)."""
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel

from app import ciocnire, clock, config, db, delegare, graf, provocare, rules_adapter

router = APIRouter()


def _verifica_token(token: str | None) -> None:
    if token != config.admin_token():
        raise HTTPException(status_code=403, detail="token de admin greșit")


class Telefon(BaseModel):
    telefon_id: str
    radacina: bool = True


class Comutator(BaseModel):
    activ: bool


class Grup(BaseModel):
    grup: list[str]


@router.get("/admin")
def pagina_admin():
    return FileResponse("app/static/admin.html")


@router.get("/admin/decizii.json")
def decizii():
    return db.ultimele_decizii(50)


@router.get("/graf.json")
def graf_json():
    return graf.graf()


@router.get("/admin/telefoane.json")
def telefoane():
    verif = db.toti_verificatii()
    nr = db.numar_intalniri_toate()
    return [{**{k: t[k] for k in ("id", "label", "buletin", "radacina", "creat_zi")},
             "status": graf.status_telefon(t, verif), "intalniri": nr.get(t["id"], 0)}
            for t in db.toate_telefoanele()]


@router.post("/admin/radacina")
def radacina(c: Telefon, x_admin_token: str | None = Header(default=None)):
    _verifica_token(x_admin_token)
    if not db.get_telefon(c.telefon_id):
        raise HTTPException(status_code=404, detail="telefon necunoscut")
    db.seteaza_radacina(c.telefon_id, c.radacina)
    if not c.radacina:
        # echipa își retrage garanția: omul e reevaluat de la zero, doar pe baza martorilor lui reali
        db.sterge_verificat(c.telefon_id)
    db.log_decizie("RADACINA" if c.radacina else "RADACINA_SCOASA", c.telefon_id,
                   "verificat față în față de echipă", clock.zi_curenta())
    rules_adapter.recalculeaza()
    return {"ok": True}


@router.post("/admin/reset_ceas")
def reset_ceas(x_admin_token: str | None = Header(default=None)):
    _verifica_token(x_admin_token)
    clock.reseteaza_ceasul()
    db.log_decizie("CEAS_RESETAT", "admin", "ziua 0 începe acum", 0)
    return {"ok": True, "zi": clock.zi_curenta()}


@router.post("/admin/reset_complet")
def reset_complet(x_admin_token: str | None = Header(default=None)):
    """Șterge TOATE datele și pornește ceasul de la ziua 0. Telefoanele se reînscriu automat."""
    _verifica_token(x_admin_token)
    db.sterge_tot()
    ciocnire.reseteaza()
    delegare.reseteaza()
    from app import verificare
    verificare.reseteaza()
    clock.reseteaza_ceasul()
    db.log_decizie("RESET_COMPLET", "admin", "toate datele șterse; ziua 0 începe acum", 0)
    return {"ok": True}


@router.post("/admin/recalculeaza")
def recalculeaza(x_admin_token: str | None = Header(default=None)):
    _verifica_token(x_admin_token)
    return {"motor": rules_adapter.MOTOR, "status": rules_adapter.recalculeaza()}


@router.post("/admin/provocare")
def porneste_provocare(c: Grup, x_admin_token: str | None = Header(default=None)):
    """Provocarea simultană: fiecare telefon din grup trebuie atins de un martor verificat diferit în 60 s."""
    _verifica_token(x_admin_token)
    try:
        return provocare.porneste(c.grup)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/admin/provocari.json")
def provocari():
    return [{k: p[k] for k in ("id", "cod", "grup", "stare", "termen")} for p in db.provocari()[:10]]


@router.get("/admin/provocare_auto")
def stare_provocare_auto():
    return {"activ": provocare.auto_activ()}


@router.post("/admin/provocare_auto")
def comuta_provocare_auto(c: Comutator, x_admin_token: str | None = Header(default=None)):
    _verifica_token(x_admin_token)
    provocare.seteaza_auto(c.activ)
    db.log_decizie("PROVOCARI_AUTOMATE_" + ("PORNITE" if c.activ else "OPRITE"), "admin",
                   "provocările pornesc singure" if c.activ else "provocările pornesc doar manual", clock.zi_curenta())
    return {"activ": c.activ}


# ---------- Modul prezentare: cifrele sălii, mari, pentru proiector ----------

@router.get("/prezentare")
def pagina_prezentare():
    return FileResponse("app/static/prezentare.html")


@router.get("/prezentare.json")
def prezentare_json():
    from app import prezentare
    return prezentare.date()


@router.get("/prezentare/link")
def prezentare_link(request: Request):
    """Linkul de intrare pentru QR: al tunelului, chiar dacă /prezentare e deschisă pe localhost."""
    from app import prezentare
    gazda = request.headers.get("host", "")
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    prezentare.tine_minte_gazda(gazda, proto)
    return prezentare.link_public(gazda, proto)



@router.get("/demo/sala")
def sala_spre_prezentare():
    """Butonul „Sala · live” și tasta S din /demo (Aylin) duc aici; vederea sălii pentru proiector e /prezentare.
    Routerul admin e inclus în main.py înaintea celui de demo, deci această rută are prioritate."""
    return RedirectResponse("/prezentare", status_code=307)



@router.post("/admin/site_reset")
def golire_site(x_admin_token: str | None = Header(default=None)):
    """Golește doar biletele și cererile site-ului demo (/site). Telefoanele, întâlnirile și statusurile rămân."""
    _verifica_token(x_admin_token)
    from app import verificare
    verificare.reseteaza()
    db.log_decizie("SITE_DEMO_GOLIT", "admin", "biletele site-ului demo au fost șterse", clock.zi_curenta())
    return {"ok": True}
