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
    assert ciocnire.stare(ia, acum=100.5)["stare"] == "astept"       # așteaptă să nu mai vină o a treia
    pa, pb = ciocnire.stare(ia, acum=101.1), ciocnire.stare(ib, acum=101.1)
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
    p = ciocnire.stare(ia, acum=100.9)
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
    ia = ciocnire.atinge(a.id, acum=100.0)["atingere_id"]
    ciocnire.atinge(b.id, acum=100.1)
    ic = ciocnire.atinge(c.id, acum=100.2)["atingere_id"]      # trei în fereastră: nu ghicim
    for i in (ia, ic):
        with pytest.raises(intalniri.Eroare):
            ciocnire.stare(i, acum=101.0)
    assert db.toate_intalnirile() == []


def test_semnatura_falsa_e_respinsa():
    a, b, c = Telefon("Ana"), Telefon("Bogdan"), Telefon("Cosmin")
    ia = ciocnire.atinge(a.id, acum=100.0)["atingere_id"]
    ciocnire.atinge(b.id, acum=100.2)
    p = ciocnire.stare(ia, acum=100.9)
    ciocnire.semneaza(p["session_id"], a.id, semneaza(a, p))
    with pytest.raises(intalniri.Eroare):
        ciocnire.semneaza(p["session_id"], b.id, semneaza(c, p))   # C semnează în locul lui B
    assert db.toate_intalnirile() == []


def test_acelasi_telefon_nu_se_imperecheaza_cu_el():
    a = Telefon("Ana")
    i1 = ciocnire.atinge(a.id, acum=100.0)["atingere_id"]
    ciocnire.atinge(a.id, acum=100.2)
    assert ciocnire.stare(i1, acum=101.0)["stare"] == "astept"


# ---------- sala plină: momentul șocului măsurat de senzor ----------

def _lov(tel, sosire, lovire):
    return ciocnire.atinge(tel.id, acum=sosire, t_lovire_ms=lovire * 1000)["atingere_id"]


def test_sala_plina_doua_perechi_in_aceeasi_secunda():
    """A-B și C-D se lovesc la 0,3 s distanță; rețeaua le aduce amestecate. Fiecare își găsește perechea corectă."""
    a, b, c, d = Telefon("A"), Telefon("B"), Telefon("C"), Telefon("D")
    ia = _lov(a, 100.20, 100.00)
    ic = _lov(c, 100.25, 100.30)
    ib = _lov(b, 100.40, 100.03)      # B ajunge după C, dar șocul lui e lângă A
    id_ = _lov(d, 100.45, 100.31)
    pa, pb, pc, pd = (ciocnire.stare(i, acum=101.1) for i in (ia, ib, ic, id_))
    assert pa["session_id"] == pb["session_id"] and pa["altul"] == "B"
    assert pc["session_id"] == pd["session_id"] and pc["altul"] == "D"


def test_sala_plina_trei_socuri_apropiate_nu_ghicim():
    a, b, c = Telefon("A"), Telefon("B"), Telefon("C")
    ids = [_lov(a, 100.2, 100.00), _lov(b, 100.3, 100.05), _lov(c, 100.4, 100.10)]
    for i in ids:
        with pytest.raises(intalniri.Eroare):
            ciocnire.stare(i, acum=101.2)


def test_sala_plina_multe_perechi():
    """20 de perechi care se lovesc în 10 s, la 0,5 s una de alta; telefoanele întreabă serverul la 0,25 s,
    ca în browser. Toate se împerechează corect, nicio pereche greșită."""
    perechi = [(Telefon(f"X{i}"), Telefon(f"Y{i}")) for i in range(20)]
    sosiri = []                                    # (sosire, telefon, lovire, pereche)
    for i, (x, y) in enumerate(perechi):
        t = 100 + i * 0.5
        sosiri += [(t + 0.15, x, t, i), (t + 0.35, y, t + 0.04, i)]
    sosiri.sort(key=lambda e: e[0])
    ids, rez = {}, {}
    pas = 100.0
    while pas < 115:
        while sosiri and sosiri[0][0] <= pas:
            sos, tel, lov, i = sosiri.pop(0)
            ids[ciocnire.atinge(tel.id, acum=sos, t_lovire_ms=lov * 1000)["atingere_id"]] = (tel, i)
        for aid, (tel, i) in ids.items():
            if aid not in rez:
                r = ciocnire.stare(aid, acum=pas)
                if r["stare"] == "pereche":
                    rez[aid] = (tel, i, r)
        pas += 0.25
    assert len(rez) == 40
    for tel, i, r in rez.values():
        x, y = perechi[i]
        assert r["altul"] == (f"Y{i}" if tel is x else f"X{i}")


def test_ceas_gresit_e_ignorat():
    """Un t_lovire absurd (ceasul telefonului nesincronizat) cade pe momentul sosirii."""
    a, b = Telefon("A"), Telefon("B")
    ia = _lov(a, 100.0, 5000.0)
    ib = ciocnire.atinge(b.id, acum=100.3)["atingere_id"]
    assert ciocnire.stare(ia, acum=101.0)["session_id"] == ciocnire.stare(ib, acum=101.0)["session_id"]
