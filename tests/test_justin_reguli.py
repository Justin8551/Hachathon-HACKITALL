"""Pasul 4 și 5: motorul provizoriu, adaptorul și /graf.json."""
from app import clock, db, graf, rules_adapter
from app.rules_provizoriu import Stare, evaluate


def test_radacinile_sunt_deplin_iar_ceilalti_gri():
    s = Stare(telefoane=[("R1", True), ("X", True)], intalniri=[], radacini={"R1"})
    r = evaluate(s, 0)
    assert r.status == {"R1": "deplin", "X": "gri"}
    assert r.cod["X"] == "ASTEAPTA_MARTORI"


def test_doi_martori_verificati_dau_partial_apoi_deplin_dupa_proba():
    s = Stare(telefoane=[("R1", True), ("R2", True), ("Ana", True)],
              intalniri=[("R1", "Ana", 0, 9), ("R2", "Ana", 0, 10)], radacini={"R1", "R2"})
    r = evaluate(s, 1, proba=14)
    assert r.status["Ana"] == "partial" and r.cod["Ana"] == "VERIFICAT_PARTIAL_PROBA"
    assert sorted(m for m, f, _ in r.sponsorizari_noi) == ["R1", "R2"]
    s.verificati_din = {"Ana": 1}
    s.sponsorizari = r.sponsorizari_noi
    assert evaluate(s, 14, proba=14).status["Ana"] == "deplin"


def test_un_singur_martor_nu_ajunge():
    s = Stare(telefoane=[("R1", True), ("Ana", True)], intalniri=[("R1", "Ana", 0, 9)], radacini={"R1"})
    assert evaluate(s, 1).status["Ana"] == "gri"


def test_fara_buletin_cere_nasi_in_3_zile():
    s = Stare(telefoane=[("R1", True), ("R2", True), ("Radu", False)],
              intalniri=[("R1", "Radu", 0, 9), ("R2", "Radu", 0, 9)], radacini={"R1", "R2"})
    r = evaluate(s, 1)
    assert r.status["Radu"] == "gri" and r.cod["Radu"] == "ASTEAPTA_NASI"
    s.intalniri += [("R1", "Radu", d, 9) for d in (1, 2)] + [("R2", "Radu", d, 9) for d in (1, 2)]
    assert evaluate(s, 3).status["Radu"] == "partial"


def test_bugetul_de_fini():
    # R1 și R2 au deja câte 3 fini în ultimele 30 de zile: nu mai pot sponsoriza
    s = Stare(telefoane=[("R1", True), ("R2", True), ("Ana", True)],
              intalniri=[("R1", "Ana", 5, 9), ("R2", "Ana", 5, 9)], radacini={"R1", "R2"},
              sponsorizari=[("R1", f"f{i}", 1) for i in range(3)] + [("R2", f"g{i}", 1) for i in range(3)])
    r = evaluate(s, 5)
    assert r.status["Ana"] == "gri" and r.cod["Ana"] == "ASTEAPTA_BUGET"
    assert evaluate(s, 31).status["Ana"] == "deplin"      # fereastra de 30 de zile a trecut (și proba)


def test_statusul_ramane_odata_castigat():
    s = Stare(telefoane=[("R1", True), ("Ana", True)], intalniri=[], radacini={"R1"}, verificati_din={"Ana": 0})
    assert evaluate(s, 2).status["Ana"] == "partial"


def _telefon(id_, radacina=False, buletin=True):
    db.adauga_telefon(id_, {"kty": "EC", "crv": "P-256", "x": id_, "y": id_}, id_, buletin, 0)
    if radacina:
        db.seteaza_radacina(id_)


def test_adaptorul_salveaza_si_scrie_doar_schimbarile(monkeypatch):
    monkeypatch.setenv("PROBA_ZILE", "14")
    clock.reseteaza_ceasul()
    for r in ("R1", "R2"):
        _telefon(r, radacina=True)
    _telefon("Ana")
    db.adauga_intalnire("R1", "Ana", 0, 9, "s1", "a", "b", "n1")
    db.adauga_intalnire("R2", "Ana", 0, 9, "s2", "a", "b", "n2")
    st = rules_adapter.recalculeaza()
    assert db.toti_verificatii()["Ana"]["nivel"] == st["Ana"]           # statusul se salvează, oricare e motorul
    if rules_adapter.MOTOR == "provizoriu":                             # motorul lui Tibi are testele lui
        assert st["Ana"] == "partial"
        assert len(db.toate_sponsorizarile()) == 2
        assert db.toti_verificatii()["Ana"]["din_zi"] == 0
    s, n = len(db.toate_sponsorizarile()), len(db.ultimele_decizii())
    rules_adapter.recalculeaza()                      # nimic nou: nici sponsorizări, nici jurnal
    assert len(db.toate_sponsorizarile()) == s and len(db.ultimele_decizii()) == n


def test_graf_json_respecta_contractul():
    _telefon("R1", radacina=True)
    _telefon("Ana")
    db.adauga_intalnire("R1", "Ana", 0, 9, "s1", "a", "b", "n1")
    db.adauga_intalnire("Ana", "R1", 1, 9, "s2", "a", "b", "n2")   # aceeași pereche, o singură muchie
    db.adauga_intalnire_respinsa("Ana", "R1", 1, "test")
    g = graf.graf()
    assert set(g) == {"zi", "nodes", "edges"}
    assert {n["id"]: n["status"] for n in g["nodes"]} == {"R1": "deplin", "Ana": "gri"}
    assert all(set(n) == {"id", "label", "kind", "status", "radacina"} for n in g["nodes"])
    kinds = [e["kind"] for e in g["edges"]]
    assert kinds.count("semnat") == 1 and kinds.count("respins") == 1


def test_resetare_completa():
    _telefon("R1", radacina=True)
    db.adauga_intalnire("R1", "R1", 10, 9, "s1", "a", "b", "n1")
    db.log_decizie("X", "R1", "", 10)
    clock.zi_curenta()
    db.sterge_tot()
    assert db.toate_telefoanele() == [] and db.toate_intalnirile() == [] and db.ultimele_decizii() == []
    assert clock.zi_curenta() == 0
