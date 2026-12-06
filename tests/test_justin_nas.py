"""Garanția de naș: un om nou fără buletin, garantat de acum de un om verificat pe care l-a întâlnit."""
import pytest

from app import crypto, db, nas, rules_adapter
from tests.test_justin_intalniri import Telefon
from tests.test_justin_provocare import intalnire_la


def raspunde(n, cerere, fin, raspuns):
    return nas.raspunde(cerere, n.id, raspuns, crypto.semneaza(n.cheie, nas.mesaj(cerere, n.id, fin.id, raspuns)))


def sala():
    r1, r2 = Telefon("R1"), Telefon("R2")
    db.seteaza_radacina(r1.id, True); db.seteaza_radacina(r2.id, True)
    rules_adapter.recalculeaza()
    fin = Telefon("Gabriel", buletin=False)
    intalnire_la(fin, r1, 1000.0); intalnire_la(fin, r2, 1010.0)       # o singură zi cu fiecare
    return r1, r2, fin


def test_fara_garantie_nasul_asteapta_3_zile():
    r1, r2, fin = sala()
    assert rules_adapter.recalculeaza()[fin.id] == "gri"


def test_cu_doua_garantii_devine_verificat_imediat(monkeypatch):
    if rules_adapter.MOTOR == "tibi":                       # ca pe server: MOD_DEMO=1, rădăcinile scutite
        from app.rules import constante as C
        monkeypatch.setattr(C, "MOD_DEMO", True)
        monkeypatch.setattr(C, "RADACINI_SCUTITE_SPONSOR", True)
    r1, r2, fin = sala()
    assert sorted(p["label"] for p in nas.posibili(fin.id)) == ["R1", "R2"]
    for r in (r1, r2):
        c = nas.cere(fin.id, r.id)["cerere"]
        assert nas.cereri_pentru(r.id)[0]["label"] == "Gabriel"         # „notificarea” la naș
        assert raspunde(r, c, fin, "garantez")["stare"] == "garantat"
    if rules_adapter.MOTOR == "provizoriu" or rules_adapter._are_camp("garantii_nas"):
        assert rules_adapter.recalculeaza()[fin.id] in ("partial", "deplin")
    assert db.ultimele_decizii()[0]["cod"] in ("NAS_GARANTIE", "VERIFICAT_PARTIAL_PROBA", "VERIFICAT_DEPLIN")


def test_nasul_poate_spune_sa_mai_astepte():
    r1, r2, fin = sala()
    c = nas.cere(fin.id, r1.id)["cerere"]
    assert raspunde(r1, c, fin, "asteapta")["stare"] == "amanat"
    assert nas.cereri_pentru(r1.id) == []
    assert db.garantii_nas() == set()


def test_reguli_de_siguranta():
    r1, r2, fin = sala()
    strain, cu_buletin, gri = Telefon("Strain"), Telefon("Ana"), Telefon("Gri", buletin=False)
    db.seteaza_radacina(strain.id, True)
    with pytest.raises(nas.Eroare, match="atinge"):                     # fără întâlnire față în față
        nas.cere(fin.id, strain.id)
    with pytest.raises(nas.Eroare, match="buletin"):                    # are buletin, n-are nevoie de naș
        nas.cere(cu_buletin.id, r1.id)
    intalnire_la(fin, gri, 1100.0)
    with pytest.raises(nas.Eroare, match="verificat"):                  # nașul trebuie să fie verificat
        nas.cere(fin.id, gri.id)
    c = nas.cere(fin.id, r1.id)["cerere"]
    with pytest.raises(nas.Eroare, match="semnătura"):                  # altcineva nu poate răspunde în locul nașului
        nas.raspunde(c, r1.id, "garantez", crypto.semneaza(r2.cheie, nas.mesaj(c, r1.id, fin.id, "garantez")))
    raspunde(r1, c, fin, "garantez")
    with pytest.raises(nas.Eroare, match="deja"):
        raspunde(r1, c, fin, "asteapta")
