"""Serviciul de atestare (app/atestare_serviciu.py) și routerul lui, cu un telefon de test."""
import pytest

from app.atestare_serviciu import ServiciuAtestare
from app.rules import atestare as A

SECRET = b"secret-de-test"
ACUM = 1_780_000_000
TELEFOANE = {"pk_ana": ("deplin", "Ana"), "pk_ion": ("partial", "Ion"), "pk_bot": ("respins", "Bot")}


def _semnatura_buna(pk, mesaj, semn):
    return semn == "semnat:" + pk + ":" + mesaj.decode("utf-8")


@pytest.fixture()
def serviciu():
    return ServiciuAtestare(A.genereaza_cheie(), SECRET, TELEFOANE.get, _semnatura_buna, ceas=lambda: ACUM)


def cerere(pk="pk_ana", site="forum.exemplu.ro", nonce="n-1", ts=ACUM, semnatura=None):
    mesaj = A.canonic({"nonce": nonce, "pk": pk, "site": site, "ts": ts}).decode("utf-8")
    return {"pk": pk, "site": site, "nonce": nonce, "ts": ts,
            "semnatura": semnatura if semnatura is not None else "semnat:" + pk + ":" + mesaj}


def chei_publice(serviciu):
    jwk = serviciu.chei()[1]["keys"][0]
    return {jwk["kid"]: jwk}


def test_de_la_telefon_la_site_cap_coada(serviciu):
    cod, corp = serviciu.cere(cerere())
    assert cod == 200
    ok, motiv, mesaj = A.verifica(corp["atestare"], chei_publice(serviciu), "forum.exemplu.ro", "n-1", ACUM + 5)
    assert ok and motiv == "OK" and mesaj["status"] == "deplin"


def test_statusul_vine_de_la_motor_nu_de_la_telefon(serviciu):
    cod, corp = serviciu.cere(cerere(pk="pk_ion"))
    assert corp["atestare"]["mesaj"]["status"] == "partial"
    cod, corp = serviciu.cere(cerere(pk="pk_bot"))
    assert corp["atestare"]["mesaj"]["status"] == "respins"       # și un respins primește un răspuns sincer


def test_semnatura_telefonului_gresita_se_refuza(serviciu):
    cod, corp = serviciu.cere(cerere(semnatura="semnat:altcineva"))
    assert (cod, corp["eroare"]) == (401, "SEMNATURA_TELEFON")


def test_semnatura_pe_alt_site_se_refuza(serviciu):
    """Cererea semnată pentru un site nu poate fi mutată pe altul."""
    c = cerere(site="forum.exemplu.ro")
    c["site"] = "banca.ro"
    assert serviciu.cere(c)[0] == 401


def test_cerere_prea_veche_sau_din_viitor(serviciu):
    assert serviciu.cere(cerere(ts=ACUM - 61)) == (400, {"eroare": "TS_INVALID"})
    assert serviciu.cere(cerere(ts=ACUM + 61)) == (400, {"eroare": "TS_INVALID"})
    assert serviciu.cere(cerere(ts=ACUM - 60))[0] == 200


def test_telefon_necunoscut(serviciu):
    assert serviciu.cere(cerere(pk="pk_necunoscut")) == (404, {"eroare": "TELEFON_NECUNOSCUT"})


@pytest.mark.parametrize("corp", [None, [], {}, {"pk": "x"}, cerere(ts="acum"), cerere(ts=True), cerere(nonce=""),
                                  cerere(nonce="x" * 129), cerere(site="   ")])
def test_cereri_prost_formate(serviciu, corp):
    cod, rasp = serviciu.cere(corp)
    assert cod == 400 and rasp["eroare"] == "FORMAT"


def test_o_functie_de_verificare_care_arunca_nu_da_500():
    def explodeaza(*a):
        raise RuntimeError("baza de date indisponibilă")
    s = ServiciuAtestare(A.genereaza_cheie(), SECRET, TELEFOANE.get, explodeaza, ceas=lambda: ACUM)
    assert s.cere(cerere())[0] == 401


def test_cheile_publice_nu_contin_cheia_privata(serviciu):
    cod, corp = serviciu.chei()
    assert cod == 200 and len(corp["keys"]) == 1 and "d" not in corp["keys"][0]


def test_verifica_pentru_site_uri_care_nu_verifica_singure(serviciu):
    atestare = serviciu.cere(cerere())[1]["atestare"]
    cod, corp = serviciu.verifica({"atestare": atestare, "site": "forum.exemplu.ro", "nonce": "n-1"})
    assert (cod, corp["valid"], corp["motiv"], corp["status"]) == (200, True, "OK", "deplin")
    cod, corp = serviciu.verifica({"atestare": atestare, "site": "alt.ro", "nonce": "n-1"})
    assert corp["valid"] is False and corp["motiv"] == "SITE"
    atestare_ion = serviciu.cere(cerere(pk="pk_ion"))[1]["atestare"]
    corp = serviciu.verifica({"atestare": atestare_ion, "site": "forum.exemplu.ro", "nonce": "n-1",
                              "status_minim": "partial"})[1]
    assert corp["valid"] is True
    corp = serviciu.verifica({"atestare": atestare_ion, "site": "forum.exemplu.ro", "nonce": "n-1"})[1]
    assert corp["motiv"] == "STATUS_INSUFICIENT"


def test_verifica_cu_corp_prost(serviciu):
    assert serviciu.verifica(None)[0] == 400
    assert serviciu.verifica({"site": "x", "nonce": "n", "status_minim": "VIP"})[0] == 400
    assert serviciu.verifica({"site": "x", "nonce": "n", "atestare": "gunoi"})[1]["valid"] is False


def test_routerul_http(serviciu):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.routers.atestare import construieste_router
    app = FastAPI()
    app.include_router(construieste_router(serviciu))
    client = TestClient(app)
    r = client.get("/.well-known/esti-uman.json")
    assert r.status_code == 200 and r.json()["keys"][0]["kty"] == "EC"
    assert r.headers["cache-control"] == "no-store"
    r = client.post("/atestare", json=cerere())
    assert r.status_code == 200 and r.json()["atestare"]["mesaj"]["status"] == "deplin"
    assert client.post("/atestare", content="nu e json").status_code == 400
    assert client.post("/atestare", json=cerere(semnatura="x")).status_code == 401
    at = r.json()["atestare"]
    assert client.post("/verifica", json={"atestare": at, "site": "forum.exemplu.ro", "nonce": "n-1"}).json()["valid"]


def test_cheia_si_secretul_se_pastreaza_intre_porniri(tmp_path):
    from app.atestare_serviciu import din_mediu
    mediu = {"ATESTARE_KEY_PATH": str(tmp_path / "keys" / "atestare.pem")}
    s1 = din_mediu(TELEFOANE.get, _semnatura_buna, mediu)
    s2 = din_mediu(TELEFOANE.get, _semnatura_buna, mediu)             # a doua pornire
    assert A.jwk_public(s1.cheie) == A.jwk_public(s2.cheie)
    assert s1.secret == s2.secret
    assert A.pseudonim(s1.secret, "Ana", "x.ro") == A.pseudonim(s2.secret, "Ana", "x.ro")   # același om, același sub


def test_secretul_din_mediu_are_prioritate(tmp_path):
    from app.atestare_serviciu import din_mediu
    s = din_mediu(TELEFOANE.get, _semnatura_buna,
                  {"ATESTARE_KEY_PATH": str(tmp_path / "k.pem"), "ATESTARE_SECRET": "din-env"})
    assert s.secret == b"din-env"
