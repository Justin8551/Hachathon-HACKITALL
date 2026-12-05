from app import clock, db


def test_telefon_si_radacina():
    db.adauga_telefon("d_1", {"kty": "EC", "crv": "P-256", "x": "a", "y": "b"}, "Justin", True, 0)
    t = db.get_telefon("d_1")
    assert t["label"] == "Justin" and t["buletin"] == 1 and t["radacina"] == 0
    db.seteaza_radacina("d_1")
    assert db.get_telefon("d_1")["radacina"] == 1


def test_intalnire_si_session_unic():
    db.adauga_intalnire("d_1", "d_2", 0, 9, "s1", "sa", "sb", "n1")
    assert len(db.toate_intalnirile()) == 1
    try:
        db.adauga_intalnire("d_1", "d_2", 0, 9, "s1", "sa", "sb", "n1")
        assert False, "aceeași sesiune nu trebuie acceptată de două ori"
    except Exception:
        pass


def test_sponsorizarile_nu_se_sterg():
    db.adauga_sponsorizare("d_1", "d_3", 2)
    db.adauga_sponsorizare("d_2", "d_3", 2)
    assert sorted(db.toate_sponsorizarile()) == [("d_1", "d_3", 2), ("d_2", "d_3", 2)]


def test_verificati_se_actualizeaza():
    db.seteaza_verificat("d_3", 2, "partial")
    db.seteaza_verificat("d_3", 9, "deplin")
    v = db.toti_verificatii()["d_3"]
    assert v["nivel"] == "deplin" and v["din_zi"] == 2   # ziua inițială rămâne


def test_jurnal_decizii():
    db.log_decizie("ASTEAPTA_MARTORI", "d_3", "1 martor verificat", 1)
    db.log_decizie("VERIFICAT_PARTIAL_PROBA", "d_3", "în probă", 2)
    d = db.ultimele_decizii()
    assert d[0]["cod"] == "VERIFICAT_PARTIAL_PROBA" and len(d) == 2
    assert db.ultimul_cod("d_3") == "VERIFICAT_PARTIAL_PROBA"


def test_liste_auz():
    db.adauga_lista_auz("d_1", 0, 9, ["d_3", "d_2"])
    assert db.toate_listele_auz() == [{"martor": "d_1", "zi": 0, "ora": 9, "telefoane": ["d_2", "d_3"]}]


def test_ceasul():
    clock.reseteaza_ceasul(acum=1000.0)
    assert clock.zi_curenta(acum=1000.0) == 0 and clock.ora_curenta(acum=1000.0) == 7
    assert clock.zi_curenta(acum=1000.0 + 59) == 0 and clock.ora_curenta(acum=1000.0 + 59) == 23
    assert clock.zi_curenta(acum=1000.0 + 60) == 1
    assert clock.zi_curenta(acum=1000.0 + 14 * 60) == 14
