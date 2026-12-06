"""„Dovedește că ești om” pe un site, în locul CAPTCHA-ului: acord semnat pe telefon, site-ul află doar statusul și un cod anonim."""
import pytest

from app import crypto, db, verificare
from tests.test_justin_intalniri import Telefon


@pytest.fixture(autouse=True)
def gol():
    verificare.reseteaza()


def raspunde(tel, cod, raspuns="da", site="Arena 2080"):
    sig = crypto.semneaza(tel.cheie, verificare.mesaj(cod, raspuns, site))
    return verificare.raspunde(cod, tel.id, raspuns, sig)


def test_om_verificat_cumpara_un_singur_bilet():
    ana = Telefon("Ana")
    db.seteaza_status(ana.id, "deplin")
    c1 = verificare.cerere("Arena 2080", "bilet")["cod"]
    v = verificare.vezi(c1)
    assert v["site"] == "Arena 2080" and "numele tău" in v["nu_afla"]
    raspunde(ana, c1)
    r = verificare.rezultat(c1)
    assert r == {"stare": "acceptat", "status": "deplin", "pseudonim": r["pseudonim"]}
    assert ana.id not in str(r) and "Ana" not in str(r)            # site-ul nu află cine e
    assert verificare.cumpara_bilet(c1)["ok"] is True
    c2 = verificare.cerere("Arena 2080", "bilet")["cod"]           # același om, alt tab
    raspunde(ana, c2)
    b = verificare.cumpara_bilet(c2)
    assert b["ok"] is False and "deja" in b["motiv"]


def test_pseudonimul_difera_intre_site_uri():
    ana = Telefon("Ana")
    assert verificare.pseudonim(ana.id, "Arena 2080") != verificare.pseudonim(ana.id, "Alt site")
    assert verificare.pseudonim(ana.id, "Arena 2080") == verificare.pseudonim(ana.id, "Arena 2080")


def test_gri_si_respins_nu_cumpara():
    gri, rau = Telefon("Gri"), Telefon("Rau")
    db.seteaza_status(rau.id, "respins")
    for tel, cuvant in ((gri, "neidentificat"), (rau, "respins")):
        c = verificare.cerere("Arena 2080", "bilet")["cod"]
        raspunde(tel, c)
        b = verificare.cumpara_bilet(c)
        assert b["ok"] is False and cuvant in b["motiv"]


def test_refuzul_nu_trimite_nimic():
    ana = Telefon("Ana")
    c = verificare.cerere("Arena 2080", "bilet")["cod"]
    raspunde(ana, c, "nu")
    assert verificare.rezultat(c) == {"stare": "refuzat", "status": None, "pseudonim": None}
    assert verificare.cumpara_bilet(c)["ok"] is False


def test_semnatura_altcuiva_sau_pe_alt_site_e_respinsa():
    ana, hot = Telefon("Ana"), Telefon("Hot")
    c = verificare.cerere("Arena 2080", "bilet")["cod"]
    with pytest.raises(verificare.Eroare):
        verificare.raspunde(c, ana.id, "da", crypto.semneaza(hot.cheie, verificare.mesaj(c, "da", "Arena 2080")))
    with pytest.raises(verificare.Eroare):
        verificare.raspunde(c, ana.id, "da", crypto.semneaza(ana.cheie, verificare.mesaj(c, "da", "Alt site")))
    assert verificare.rezultat(c)["stare"] == "astept"


def test_cererea_expira_si_nu_se_raspunde_de_doua_ori():
    ana = Telefon("Ana")
    c = verificare.cerere("Arena 2080", "bilet", acum=1000.0)["cod"]
    with pytest.raises(verificare.Eroare, match="expirat"):
        verificare.vezi(c, acum=1000.0 + verificare.CERERE_SECUNDE + 1)
    c2 = verificare.cerere("Arena 2080", "bilet")["cod"]
    raspunde(ana, c2)
    with pytest.raises(verificare.Eroare, match="deja"):
        raspunde(ana, c2)


# ---------- legătura cu atestarea lui Tibi ----------

def test_functiile_cerute_de_tibi():
    from app import atestare_legatura as L
    ana = Telefon("Ana")
    db.seteaza_status(ana.id, "partial")
    assert L.status_pentru_telefon(ana.pk) == ("partial", ana.id)     # fără contopire: identitatea = telefonul
    assert L.status_pentru_telefon("nu.exista") is None
    m = b'{"nonce":"N1","pk":"x","site":"arena2080.example","ts":1}'
    assert L.verifica_semnatura_telefon(ana.pk, m, crypto.semneaza(ana.cheie, m)) is True
    assert L.verifica_semnatura_telefon(ana.pk, m + b" ", crypto.semneaza(ana.cheie, m)) is False
    assert L.verifica_semnatura_telefon("nu.exista", m, crypto.semneaza(ana.cheie, m)) is False


def test_fara_atestare_site_ul_merge_la_fel(monkeypatch):
    from app import atestare_legatura as L
    monkeypatch.setattr(L, "serviciu", None)
    ana = Telefon("Ana"); db.seteaza_status(ana.id, "deplin")
    c = verificare.cerere("Arena 2080", "bilet", site_id="arena2080.example")["cod"]
    raspunde(ana, c)
    assert "atestare" not in verificare.rezultat(c)
    assert verificare.cumpara_bilet(c)["ok"] is True


def _atestare_falsa(monkeypatch):
    """Imită app/rules/atestare.py al lui Tibi: emite un token, verifica întoarce (ok, motiv, {sub, status})."""
    import hashlib, sys, types
    from app import atestare_legatura as L
    ORDINE = ["respins", "gri", "partial", "deplin"]
    emise = {}
    fals = types.ModuleType("app.rules.atestare")

    def emite(cheie, status, ident, site, nonce, secret, acum):
        tok = f"TOK{len(emise)}"
        emise[tok] = {"status": status, "sub": hashlib.sha256(f"{ident}|{site}".encode()).hexdigest()[:16],
                      "site": site, "nonce": nonce}
        return tok

    def verifica(tok, chei, site, nonce, acum, minim):
        m = emise.get(tok)
        if not m or m["site"] != site or m["nonce"] != nonce:
            return False, "NEPOTRIVIRE", None
        if ORDINE.index(m["status"]) < ORDINE.index(minim):
            return False, "STATUS_SUB_MINIM", m
        return True, "OK", m

    fals.emite, fals.verifica = emite, verifica
    fals.jwk_public = lambda cheie: {"kid": "k1"}
    monkeypatch.setitem(sys.modules, "app.rules.atestare", fals)
    import app.rules as R
    monkeypatch.setattr(R, "atestare", fals, raising=False)
    monkeypatch.setattr(L, "serviciu", types.SimpleNamespace(cheie="K", secret=b"S"))
    return emise


def cumpara(tel, site_id="arena2080.example"):
    c = verificare.cerere("Arena 2080", "bilet", site_id=site_id)["cod"]
    raspunde(tel, c)
    return c, verificare.cumpara_bilet(c)


def test_cu_atestare_un_singur_pseudonim_sub(monkeypatch):
    emise = _atestare_falsa(monkeypatch)
    ana = Telefon("Ana"); db.seteaza_status(ana.id, "deplin")
    c, b = cumpara(ana)
    r = verificare.rezultat(c)
    assert r["atestare"] in emise and b["ok"] is True
    assert r["pseudonim"] == emise[r["atestare"]]["sub"] == b["pseudonim"]     # un singur pseudonim: sub


def test_doua_telefoane_ale_aceluiasi_om_un_singur_bilet(monkeypatch):
    _atestare_falsa(monkeypatch)
    t1, t2 = Telefon("Justin"), Telefon("Justin laptop")
    for t in (t1, t2):
        db.seteaza_status(t.id, "partial")
    db.seteaza_identitati({t1.id: t1.id, t2.id: t1.id})          # motorul i-a contopit: același om
    from app import atestare_legatura as L
    assert L.status_pentru_telefon(t2.pk) == ("partial", t1.id)
    assert cumpara(t1)[1]["ok"] is True
    b2 = cumpara(t2)[1]
    assert b2["ok"] is False and "deja" in b2["motiv"]


def test_codul_e_de_unica_folosinta(monkeypatch):
    _atestare_falsa(monkeypatch)
    ana = Telefon("Ana"); db.seteaza_status(ana.id, "deplin")
    c, b = cumpara(ana)
    assert b["ok"] is True
    b2 = verificare.cumpara_bilet(c)
    assert b2["ok"] is False and "folosit" in b2["motiv"]


def test_cu_atestare_gri_si_respins_nu_primesc_bilet(monkeypatch):
    _atestare_falsa(monkeypatch)
    gri, rau = Telefon("Gri"), Telefon("Rau")
    db.seteaza_status(rau.id, "respins")
    assert "neidentificat" in cumpara(gri)[1]["motiv"]
    assert "respins" in cumpara(rau)[1]["motiv"]


def test_status_minim_deplin(monkeypatch):
    _atestare_falsa(monkeypatch)
    monkeypatch.setattr(verificare, "STATUS_MINIM", "deplin")
    ana = Telefon("Ana"); db.seteaza_status(ana.id, "partial")
    b = cumpara(ana)[1]
    assert b["ok"] is False and "complet" in b["motiv"]


def test_adaptorul_pastreaza_identitatile_din_motor():
    from app import rules_adapter
    a, b = Telefon("A"), Telefon("B")
    rules_adapter.recalculeaza()
    assert db.identitate(a.id) == a.id and db.identitate(b.id) == b.id
    assert db.identitate("necunoscut") == "necunoscut"


def test_portofelul_arata_biletul_pe_telefon():
    ana = Telefon("Ana"); db.seteaza_status(ana.id, "deplin")
    assert verificare.aprobari(ana.id) == []
    c = verificare.cerere("Arena 2080", "bilet")["cod"]
    raspunde(ana, c)
    assert verificare.aprobari(ana.id)[0]["bilet"] is False          # doar verificat
    verificare.cumpara_bilet(c)
    a = verificare.aprobari(ana.id)
    assert len(a) == 1 and a[0]["site"] == "Arena 2080" and a[0]["bilet"] is True
    from app import intalniri
    assert intalniri.profil(ana.id)["aprobari"][0]["bilet"] is True
    verificare.reseteaza()                                             # „Golește biletele site-ului demo”
    assert verificare.aprobari(ana.id) == []
    assert verificare.cumpara_bilet(cumpara_din_nou(ana))["ok"] is True


def cumpara_din_nou(tel):
    c = verificare.cerere("Arena 2080", "bilet")["cod"]
    raspunde(tel, c)
    return c


def test_rezultatul_ajunge_pe_telefon():
    ana = Telefon("Ana"); db.seteaza_status(ana.id, "deplin")
    c = verificare.cerere("Arena 2080", "bilet")["cod"]
    raspunde(ana, c)
    assert verificare.rezultat_pentru_telefon(c)["gata"] is False      # site-ul n-a decis încă
    verificare.cumpara_bilet(c)
    r = verificare.rezultat_pentru_telefon(c)
    assert r["gata"] and r["ok"] and r["status"] == "deplin" and r["site"] == "Arena 2080"
    c2 = verificare.cerere("Arena 2080", "bilet")["cod"]
    raspunde(ana, c2); verificare.cumpara_bilet(c2)
    r2 = verificare.rezultat_pentru_telefon(c2)
    assert r2["ok"] is False and "deja" in r2["motiv"]
    c3 = verificare.cerere("Arena 2080", "bilet")["cod"]
    raspunde(ana, c3, "nu")
    assert verificare.rezultat_pentru_telefon(c3) == {"gata": True, "refuzat": True, "site": "Arena 2080"}
