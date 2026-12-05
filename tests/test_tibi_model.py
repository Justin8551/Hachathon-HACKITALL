"""Pasul 1: modelul si constantele (fara motor)."""
import importlib

from app.rules import constante as C
from app.rules.model import Intalnire, ListaAuz, Rezultat, Sponsorizare, Stare, Telefon


def test_tipurile_se_pot_da_ca_tupluri():
    assert Intalnire("d_1", "d_2", 3, 14) == ("d_1", "d_2", 3, 14)
    assert Telefon("d_1", True).buletin is True
    assert ListaAuz("d_1", 3, 14, ("d_2", "d_3")).telefoane == ("d_2", "d_3")
    assert Sponsorizare("d_1", "d_9", 5).fin == "d_9"


def test_stare_si_rezultat_au_valori_implicite_separate():
    a, b = Stare(telefoane=[], intalniri=[]), Stare(telefoane=[], intalniri=[])
    a.radacini.add("d_1")
    assert b.radacini == set()          # nu se imparte aceeasi multime
    r = Rezultat(status={}, cod={}, identitate_a={}, sponsorizari_noi=[], verificati_noi={})
    assert r.fara_continuitate_zile == {}


def test_constantele_din_document():
    assert (C.MERGE_CO, C.MERGE_MIN_ORE) == (0.9, 10)
    assert (C.J_COMP, C.CO_COMP, C.COMP_MIN_ORE) == (0.25, 0.05, 10)
    assert (C.TRUST_FRAC, C.GREUTATE_MAX) == (0.2, 5)
    assert (C.T_CONT, C.CONT_FEREASTRA) == (2, 7)
    assert (C.BUDGET, C.BUDGET_PERIOD) == (3, 30)
    assert (C.PROBA, C.NAS_DAYS, C.NOCONT_MAX) == (14, 3, 14)
    assert (C.MIN_MARTORI_SPONSOR, C.SPONSOR_FEREASTRA) == (3, 7)
    assert C.MERGE_MIN_MARTORI == 3
    assert C.MERGE_DOAR_MARTORI_VERIFICATI is True
    assert C.RADACINI_SCUTITE_SPONSOR is False


def test_constantele_se_pot_suprascrie_din_mediu(monkeypatch):
    monkeypatch.setenv("PROBA", "7")
    monkeypatch.setenv("RADACINI_SCUTITE_SPONSOR", "1")
    try:
        importlib.reload(C)
        assert C.PROBA == 7 and C.RADACINI_SCUTITE_SPONSOR is True
    finally:
        monkeypatch.undo()
        importlib.reload(C)
    assert C.PROBA == 14
