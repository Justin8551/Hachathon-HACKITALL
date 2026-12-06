"""Pasul 6: provocarea simultană. Un om cu două telefoane nu poate fi atins de doi martori diferiți în același minut."""
import pytest

from app import db, intalniri, provocare, rules_adapter
from tests.test_justin_intalniri import Telefon


def intalnire_la(a, b, t):
    s = intalniri.start(a.id, acum=t)
    ts = "1"
    intalniri.alatura(s["session_id"], b.id, ts, b.semneaza(s, a.pk, b.pk, ts), acum=t + 1)
    st = intalniri.stare_sesiune(s["session_id"])
    intalniri.confirma(s["session_id"], a.semneaza(s, s["pk_a"], st["pk_b"], st["ts"]), acum=t + 2)


def sala():
    """Doi martori rădăcină (M1, M2) și două telefoane suspecte (X1, X2)."""
    m1, m2, x1, x2 = Telefon("M1"), Telefon("M2"), Telefon("X1"), Telefon("X2")
    db.seteaza_radacina(m1.id, True)
    db.seteaza_radacina(m2.id, True)
    return m1, m2, x1, x2


def test_trecuta_cu_martori_diferiti():
    m1, m2, x1, x2 = sala()
    p = provocare.porneste([x1.id, x2.id], acum=1000.0)
    assert provocare.pentru_telefon(x1.id, acum=1010.0)["secunde"] == 50
    intalnire_la(x1, m1, 1010.0)
    assert provocare.evalueaza(acum=1015.0) == []               # încă lipsește X2
    intalnire_la(m2, x2, 1020.0)
    assert provocare.evalueaza(acum=1025.0) == [(p["id"], "trecuta")]
    assert db.ultimele_decizii()[0]["cod"] == "PROVOCARE_TRECUTA"
    assert provocare.pentru_telefon(x1.id) is None


def test_acelasi_martor_pentru_ambele_nu_ajunge():
    m1, m2, x1, x2 = sala()
    p = provocare.porneste([x1.id, x2.id], acum=1000.0)
    intalnire_la(x1, m1, 1010.0)
    intalnire_la(x2, m1, 1020.0)                                # un singur martor: putea fi același om
    assert provocare.evalueaza(acum=1030.0) == []
    assert provocare.evalueaza(acum=1061.0) == [(p["id"], "esuata")]


def test_intalnirile_dinainte_nu_conteaza():
    m1, m2, x1, x2 = sala()
    intalnire_la(x1, m1, 900.0)
    intalnire_la(x2, m2, 900.0)
    p = provocare.porneste([x1.id, x2.id], acum=1000.0)
    assert provocare.evalueaza(acum=1061.0) == [(p["id"], "esuata")]


def test_martorul_din_grup_nu_conteaza():
    m1, m2, x1, x2 = sala()
    db.seteaza_radacina(x2.id, True)                             # chiar dacă X2 ar fi verificat
    p = provocare.porneste([x1.id, x2.id], acum=1000.0)
    intalnire_la(x1, x2, 1010.0)
    intalnire_la(x2, m1, 1020.0)
    assert provocare.evalueaza(acum=1061.0) == [(p["id"], "esuata")]


def test_esuata_grupul_devine_un_singur_corp():
    m1, m2, x1, x2 = sala()
    intalnire_la(x1, m1, 900.0); intalnire_la(x1, m2, 901.0)
    intalnire_la(x2, m1, 902.0); intalnire_la(x2, m2, 903.0)
    st = rules_adapter.recalculeaza()
    if rules_adapter.MOTOR == "provizoriu":
        assert st[x1.id] == "partial" and st[x2.id] == "partial"
    provocare.porneste([x1.id, x2.id], acum=1000.0)
    provocare.evalueaza(acum=1061.0)
    st = rules_adapter.recalculeaza()
    if rules_adapter.MOTOR == "provizoriu":
        assert st[x1.id] == "partial"                            # primul înscris rămâne
        assert st[x2.id] == "respins"
        assert intalniri.profil(x2.id)["status"] == "respins"
        assert rules_adapter.recalculeaza()[x2.id] == "respins"  # rămâne respins și la recalculări


def test_grup_prea_mic_sau_necunoscut():
    m1, *_ = sala()
    with pytest.raises(ValueError):
        provocare.porneste([m1.id])
    with pytest.raises(ValueError):
        provocare.porneste([m1.id, "d_nuexista"])


# ---------- pornire automată ----------

def test_porneste_singura_pentru_un_om_cu_doua_telefoane():
    m1, m2, x1, x2 = sala()
    intalnire_la(x1, m1, 1000.0); intalnire_la(x2, m1, 1010.0)     # Ana atinge telefonul 1, apoi telefonul 2
    assert provocare.detecteaza(acum=1015.0) == []                  # un singur martor comun: încă nimic
    intalnire_la(x1, m2, 1100.0); intalnire_la(x2, m2, 1105.0)     # la fel la Bogdan
    pornite = provocare.detecteaza(acum=1110.0)
    assert [p["grup"] for p in pornite] == [sorted([x1.id, x2.id])]
    assert "automat" in db.ultimele_decizii()[0]["detalii"]
    assert provocare.detecteaza(acum=1120.0) == []                  # o singură dată pe pereche
    assert provocare.pentru_telefon(x2.id, acum=1120.0)["secunde"] == 50


def test_nu_porneste_cand_atingerile_sunt_departe_in_timp():
    m1, m2, x1, x2 = sala()
    intalnire_la(x1, m1, 1000.0); intalnire_la(x2, m1, 2000.0)
    intalnire_la(x1, m2, 3000.0); intalnire_la(x2, m2, 4000.0)
    assert provocare.detecteaza(acum=4010.0) == []


def test_nu_porneste_pentru_radacini():
    m1, m2, x1, x2 = sala()
    db.seteaza_radacina(x1.id, True)
    intalnire_la(x1, m1, 1000.0); intalnire_la(x2, m1, 1010.0)
    intalnire_la(x1, m2, 1100.0); intalnire_la(x2, m2, 1105.0)
    assert provocare.detecteaza(acum=1110.0) == []


def test_scenariul_complet_automat():
    """Fără admin: perechea e prinsă, nu trece provocarea, al doilea telefon devine respins."""
    m1, m2, x1, x2 = sala()
    intalnire_la(x1, m1, 1000.0); intalnire_la(x2, m1, 1010.0)
    intalnire_la(x1, m2, 1100.0); intalnire_la(x2, m2, 1105.0)
    provocare.detecteaza(acum=1110.0)
    intalnire_la(x1, m1, 1120.0); intalnire_la(x2, m1, 1130.0)     # același martor pentru amândouă
    assert provocare.evalueaza(acum=1171.0)[0][1] == "esuata"
    st = rules_adapter.recalculeaza()
    if rules_adapter.MOTOR == "provizoriu":
        assert st[x2.id] == "respins"


def test_coada_din_sala_nu_e_suspecta():
    """Rădăcinile ating pe rând mai mulți oameni; doar vecinii din coadă la AMBII martori ar fi suspecți."""
    m1, m2, x1, x2 = sala()
    y, z = Telefon("Y"), Telefon("Z")
    for i, t in enumerate((x1, y, x2, z)):
        intalnire_la(t, m1, 1000.0 + 5 * i)
    for i, t in enumerate((x2, x1, z, y)):
        intalnire_la(t, m2, 1100.0 + 5 * i)
    assert provocare.detecteaza(acum=1200.0) == []


def test_ramane_identitatea_cu_cea_mai_multa_incredere():
    """Cazul din demo: Gabriel (laptop, fără buletin, gri) înscris primul, Justin (telefon, buletin, deplin) al doilea."""
    m1, m2 = Telefon("M1"), Telefon("M2")
    db.seteaza_radacina(m1.id, True); db.seteaza_radacina(m2.id, True)
    gabriel, justin = Telefon("Gabriel", buletin=False), Telefon("Justin", buletin=True)
    intalnire_la(justin, m1, 900.0); intalnire_la(justin, m2, 901.0)
    st = rules_adapter.recalculeaza()
    if rules_adapter.MOTOR == "provizoriu":
        assert st[justin.id] in ("partial", "deplin")
    p = provocare.porneste([gabriel.id, justin.id], acum=1000.0)
    provocare.evalueaza(acum=1061.0)
    assert db.provocari("esuata")[0]["raspunsuri"]["pastrat"] == justin.id
    if rules_adapter.MOTOR == "provizoriu":
        for _ in range(3):                                       # decizia nu se mai schimbă la recalculări
            st = rules_adapter.recalculeaza()
            assert st[gabriel.id] == "respins" and st[justin.id] != "respins"


def test_provocarile_automate_se_pot_opri_din_admin():
    m1, m2, x1, x2 = sala()
    provocare.seteaza_auto(False)
    intalnire_la(x1, m1, 1000.0); intalnire_la(x2, m1, 1010.0)
    intalnire_la(x1, m2, 1100.0); intalnire_la(x2, m2, 1105.0)
    assert provocare.detecteaza(acum=1110.0) == []
    provocare.seteaza_auto(True)
    assert len(provocare.detecteaza(acum=1120.0)) == 1


def test_provocare_auto_implicit_din_mediu(monkeypatch):
    monkeypatch.setenv("PROVOCARE_AUTO", "0")
    assert provocare.auto_activ() is False
    provocare.seteaza_auto(True)
    assert provocare.auto_activ() is True


def test_provocarea_picata_sterge_statutul_castigat():
    """Cerința motorului lui Tibi: la eșec, telefoanele grupului ies din verificati_din (statutul se recâștigă prin martori)."""
    m1, m2, x1, x2 = sala()
    intalnire_la(x1, m1, 900.0); intalnire_la(x1, m2, 901.0)
    intalnire_la(x2, m1, 902.0); intalnire_la(x2, m2, 903.0)
    rules_adapter.recalculeaza()
    for x in (x1, x2):
        db.marcheaza_verificat_din(x.id, 0)                      # amândoi aveau statut câștigat
    assert {x1.id, x2.id} <= set(rules_adapter.construieste_stare().verificati_din)
    provocare.porneste([x1.id, x2.id], acum=1000.0)
    provocare.evalueaza(acum=1061.0)
    vd = rules_adapter.construieste_stare().verificati_din
    assert x1.id not in vd and x2.id not in vd
