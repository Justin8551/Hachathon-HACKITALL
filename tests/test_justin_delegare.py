"""Pasul 7: delegarea. Un agent AI acționează doar dacă un om cu încredere deplină răspunde pentru el, acum."""
import time

import pytest

from app import crypto, db, delegare
from tests.test_justin_intalniri import Telefon


class Agent:
    def __init__(self):
        self.cheie = crypto.cheie_noua()
        self.jwk = crypto.jwk_din_cheie(self.cheie.public_key())
        self.pk = crypto.amprenta_jwk(self.jwk)

    def actiune(self, act, ts=None, cheie=None):
        ts = ts or str(int(time.time() * 1000))
        sig = crypto.semneaza(cheie or self.cheie, delegare.mesaj_actiune(self.pk, act, ts))
        return delegare.actiune(self.pk, act, ts, sig)


def delega(om, agent, scop=("vot", "postare"), expira=None):
    c = delegare.cerere(agent.jwk, list(scop))
    v = delegare.vezi_cerere(c["cod"])
    expira = expira or str(int(time.time()) + 3600)
    sig = crypto.semneaza(om.cheie, delegare.mesaj_delegare(om.pk, v["agent"], c["cod"], v["scop"], expira))
    return delegare.semneaza(om.id, c["cod"], expira, sig)


@pytest.fixture(autouse=True)
def curat():
    delegare.reseteaza()


def test_om_deplin_delega_si_agentul_actioneaza():
    om, ag = Telefon("Ana"), Agent()
    db.seteaza_radacina(om.id, True)
    assert delega(om, ag)["scop"] == "postare,vot"
    r = ag.actiune("vot")
    assert r["ok"] and r["in_numele"] == om.id
    assert db.ultimele_decizii()[0]["cod"] == "DELEGARE_ACCEPTATA"


def test_agent_fara_delegare_e_respins():
    with pytest.raises(delegare.Eroare):
        Agent().actiune("vot")
    assert db.ultimele_decizii()[0]["cod"] == "DELEGARE_INVALIDA"


def test_om_partial_nu_poate_delega():
    om, ag = Telefon("Ana"), Agent()
    db.seteaza_verificat(om.id, 0, "partial")
    with pytest.raises(delegare.Eroare):
        delega(om, ag)


def test_actiune_in_afara_scopului():
    om, ag = Telefon("Ana"), Agent()
    db.seteaza_radacina(om.id, True)
    delega(om, ag, scop=["postare"])
    with pytest.raises(delegare.Eroare):
        ag.actiune("vot")


def test_reluarea_si_semnatura_falsa_sunt_respinse():
    om, ag = Telefon("Ana"), Agent()
    db.seteaza_radacina(om.id, True)
    delega(om, ag)
    ts = str(int(time.time() * 1000))
    ag.actiune("vot", ts)
    with pytest.raises(delegare.Eroare):
        ag.actiune("vot", ts)                                    # aceeași cerere trimisă din nou
    with pytest.raises(delegare.Eroare):
        ag.actiune("vot", cheie=crypto.cheie_noua())             # altcineva se dă drept agent
    with pytest.raises(delegare.Eroare):
        ag.actiune("vot", ts=str(int(time.time() * 1000) - 120_000))   # cerere veche


def test_omul_isi_pierde_increderea_agentul_e_oprit_pe_loc():
    om, ag = Telefon("Ana"), Agent()
    db.seteaza_radacina(om.id, True)
    delega(om, ag)
    ag.actiune("vot")
    db.seteaza_radacina(om.id, False)                            # de ex. respins după o provocare
    with pytest.raises(delegare.Eroare):
        ag.actiune("postare")


def test_semnatura_omului_falsa_sau_expirare_prea_lunga():
    om, alt, ag = Telefon("Ana"), Telefon("Rău"), Agent()
    db.seteaza_radacina(om.id, True)
    c = delegare.cerere(ag.jwk, ["vot"])
    exp = str(int(time.time()) + 3600)
    sig = crypto.semneaza(alt.cheie, delegare.mesaj_delegare(om.pk, ag.pk, c["cod"], "vot", exp))
    with pytest.raises(delegare.Eroare):
        delegare.semneaza(om.id, c["cod"], exp, sig)
    with pytest.raises(delegare.Eroare):
        delega(om, ag, expira=str(int(time.time()) + 10 * 86400))
