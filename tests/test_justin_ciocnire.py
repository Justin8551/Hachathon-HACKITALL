"""Ciocnirea: împerechere după timp, ambiguitate, expirare și semnătura dublă."""
import pytest

from app import ciocnire, crypto, db, intalniri
from tests.test_justin_intalniri import Telefon


@pytest.fixture(autouse=True)
def gol():
    ciocnire.reseteaza()
    yield


def semneaza(tel, p):
    return crypto.semneaza(tel.cheie, intalniri.mesaj(p["session_id"], p["nonce"], p["pk_a"], p["pk_b"], p["ts"]))


def test_doua_atingeri_in_aceeasi_secunda_devin_intalnire():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    ia = ciocnire.atinge(a.id, acum=100.0)["atingere_id"]
    ib = ciocnire.atinge(b.id, acum=100.4)["atingere_id"]
    pa, pb = ciocnire.stare(ia, acum=100.5), ciocnire.stare(ib, acum=100.5)
    assert pa["stare"] == pb["stare"] == "pereche" and pa["rol"] == "a" and pb["rol"] == "b"
    assert pa["session_id"] == pb["session_id"] and pa["altul"] == "Bogdan"
    assert ciocnire.semneaza(pb["session_id"], b.id, semneaza(b, pb))["stare"] == "astept_celalalt"
    r = ciocnire.semneaza(pa["session_id"], a.id, semneaza(a, pa))
    assert r["stare"] == "acceptat" and len(db.toate_intalnirile()) == 1
    assert db.ultimele_decizii()[0]["cod"] == intalniri.COD_ACCEPTAT


def test_ordinea_semnaturilor_nu_conteaza():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    ia = ciocnire.atinge(a.id, acum=100.0)["atingere_id"]
    ciocnire.atinge(b.id, acum=100.2)
    p = ciocnire.stare(ia, acum=100.3)
    ciocnire.semneaza(p["session_id"], a.id, semneaza(a, p))
    assert ciocnire.semneaza(p["session_id"], b.id, semneaza(b, p))["stare"] == "acceptat"


def test_prea_departe_in_timp_nu_se_imperecheaza():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    ia = ciocnire.atinge(a.id, acum=100.0)["atingere_id"]
    ciocnire.atinge(b.id, acum=100.0 + ciocnire.FEREASTRA + 0.5)
    with pytest.raises(intalniri.Eroare):
        ciocnire.stare(ia, acum=104.0)


def test_trei_deodata_e_ambiguu():
    a, b, c = Telefon("Ana"), Telefon("Bogdan"), Telefon("Cosmin")
    ciocnire.atinge(a.id, acum=100.0)
    ciocnire.atinge(b.id, acum=100.1)                 # A și B se împerechează
    ic = ciocnire.atinge(c.id, acum=100.2)["atingere_id"]
    assert ciocnire.stare(ic, acum=100.3)["stare"] == "astept"   # C rămâne singur
    a2, b2, c2 = Telefon("A2"), Telefon("B2"), Telefon("C2")
    ciocnire.atinge(a2.id, acum=200.0)
    ciocnire.atinge(b2.id, acum=200.0 + ciocnire.FEREASTRA + 0.1)  # nu se împerechează cu a2
    ic2 = ciocnire.atinge(c2.id, acum=200.0 + 1.0)["atingere_id"]  # în fereastra ambelor
    with pytest.raises(intalniri.Eroare):
        ciocnire.stare(ic2, acum=201.1)


def test_semnatura_falsa_e_respinsa():
    a, b, c = Telefon("Ana"), Telefon("Bogdan"), Telefon("Cosmin")
    ia = ciocnire.atinge(a.id, acum=100.0)["atingere_id"]
    ciocnire.atinge(b.id, acum=100.2)
    p = ciocnire.stare(ia, acum=100.3)
    ciocnire.semneaza(p["session_id"], a.id, semneaza(a, p))
    with pytest.raises(intalniri.Eroare):
        ciocnire.semneaza(p["session_id"], b.id, semneaza(c, p))   # C semnează în locul lui B
    assert db.toate_intalnirile() == []


def test_acelasi_telefon_nu_se_imperecheaza_cu_el():
    a = Telefon("Ana")
    i1 = ciocnire.atinge(a.id, acum=100.0)["atingere_id"]
    ciocnire.atinge(a.id, acum=100.2)
    assert ciocnire.stare(i1, acum=100.3)["stare"] == "astept"
