"""Întâlnirea prin QR, testată cu un „telefon” Python care semnează exact ca browserul."""
import pytest

from app import crypto, db, intalniri


class Telefon:
    def __init__(self, label, buletin=True):
        self.cheie = crypto.cheie_noua()
        self.jwk = crypto.jwk_din_cheie(self.cheie.public_key())
        r = intalniri.inscriere(self.jwk, label, buletin)
        self.id = r["telefon_id"]
        self.pk = crypto.amprenta_jwk(self.jwk)

    def semneaza(self, s, pk_a, pk_b, ts):
        return crypto.semneaza(self.cheie, intalniri.mesaj(s["session_id"], s["nonce"], pk_a, pk_b, ts))


def intalnire(a, b, ts="1700000000000"):
    s = intalniri.start(a.id, acum=1000.0)
    intalniri.alatura(s["session_id"], b.id, ts, b.semneaza(s, a.pk, b.pk, ts), acum=1010.0)
    st = intalniri.stare_sesiune(s["session_id"])
    return s, intalniri.confirma(s["session_id"], a.semneaza(s, s["pk_a"], st["pk_b"], st["ts"]), acum=1020.0)


def test_intalnire_valida_e_acceptata():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    _, r = intalnire(a, b)
    assert r["stare"] == "acceptat"
    assert len(db.toate_intalnirile()) == 1
    assert db.ultimele_decizii()[0]["cod"] == intalniri.COD_ACCEPTAT
    assert intalniri.profil(a.id)["nr_intalniri"] == 1


def test_semnatura_lui_b_falsa_e_respinsa():
    a, b, c = Telefon("Ana"), Telefon("Bogdan"), Telefon("Cosmin")
    s = intalniri.start(a.id, acum=1000.0)
    sig_falsa = c.semneaza(s, a.pk, b.pk, "1")          # C semnează în numele lui B
    with pytest.raises(intalniri.Eroare):
        intalniri.alatura(s["session_id"], b.id, "1", sig_falsa, acum=1001.0)
    assert db.toate_intalnirile() == []
    assert db.ultimele_decizii()[0]["cod"] == intalniri.COD_RESPINS


def test_semnatura_lui_a_pe_alt_mesaj_e_respinsa():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    s = intalniri.start(a.id, acum=1000.0)
    intalniri.alatura(s["session_id"], b.id, "5", b.semneaza(s, a.pk, b.pk, "5"), acum=1001.0)
    with pytest.raises(intalniri.Eroare):
        intalniri.confirma(s["session_id"], a.semneaza(s, a.pk, b.pk, "6"), acum=1002.0)   # alt ts
    assert db.toate_intalnirile() == []


def test_sesiunea_nu_se_poate_folosi_de_doua_ori():
    a, b, c = Telefon("Ana"), Telefon("Bogdan"), Telefon("Cosmin")
    s, _ = intalnire(a, b)
    with pytest.raises(intalniri.Eroare):
        intalniri.alatura(s["session_id"], c.id, "9", c.semneaza(s, a.pk, c.pk, "9"), acum=1030.0)
    assert len(db.toate_intalnirile()) == 1


def test_sesiunea_expirata_e_respinsa():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    s = intalniri.start(a.id, acum=1000.0)
    with pytest.raises(intalniri.Eroare):
        intalniri.alatura(s["session_id"], b.id, "1", b.semneaza(s, a.pk, b.pk, "1"),
                          acum=1000.0 + intalniri.SESIUNE_SECUNDE + 1)


def test_nu_te_poti_intalni_cu_tine():
    a = Telefon("Ana")
    s = intalniri.start(a.id, acum=1000.0)
    with pytest.raises(intalniri.Eroare):
        intalniri.alatura(s["session_id"], a.id, "1", a.semneaza(s, a.pk, a.pk, "1"), acum=1001.0)


def test_atacul_unilateral_e_mereu_respins():
    a, b = Telefon("Bot"), Telefon("Aylin")
    with pytest.raises(intalniri.Eroare):
        intalniri.unilateral(a.id, b.id, "orice")
    assert db.intalniri_respinse()[0]["a"] == a.id
    assert db.ultimele_decizii()[0]["cod"] == intalniri.COD_RESPINS


def test_poarta_captcha():
    k = crypto.jwk_din_cheie(crypto.cheie_noua().public_key())
    with pytest.raises(intalniri.Eroare):
        intalniri.inscriere(k, "bot", True, capcana="http://spam")
    with pytest.raises(intalniri.Eroare):
        intalniri.inscriere(k, "bot", True, durata_ms=200)
    assert db.ultimele_decizii()[0]["cod"] == "TOO_FAST"


def test_buletin_simulat_si_nas():
    cu = intalniri.inscriere(crypto.jwk_din_cheie(crypto.cheie_noua().public_key()), "Ana", True)
    fara = intalniri.inscriere(crypto.jwk_din_cheie(crypto.cheie_noua().public_key()), "Radu", False)
    assert crypto.verifica_token_buletin(cu["token_buletin"], cu["telefon_id"])
    assert "token_buletin" not in fara


def test_mesajul_e_identic_cu_cel_din_browser():
    # phone.js construiește: chei sortate, fără spații, valori șir
    m = intalniri.mesaj("sid", "n", "xa.ya", "xb.yb", "123")
    assert m == b'{"nonce":"n","pk_a":"xa.ya","pk_b":"xb.yb","session_id":"sid","ts":"123"}'


def test_cod_scurt_si_info_pentru_b():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    s = intalniri.start(a.id, acum=1000.0)
    assert len(s["session_id"]) == 8 and s["session_id"].isupper()
    info = intalniri.info_sesiune(s["session_id"].lower(), acum=1001.0)   # tastat cu litere mici
    assert info["pk_a"] == a.pk and info["nonce"] == s["nonce"] and info["label_a"] == "Ana"
    ts = "42"
    intalniri.alatura(info["session_id"], b.id, ts, b.semneaza(s, info["pk_a"], b.pk, ts), acum=1002.0)
    with pytest.raises(intalniri.Eroare):          # după ce B s-a alăturat, codul nu mai e valabil
        intalniri.info_sesiune(s["session_id"], acum=1003.0)


def test_telefonul_respins_nu_mai_face_intalniri():
    from app import ciocnire
    a, b, c = Telefon("Ana"), Telefon("Bogdan"), Telefon("Cosmin")
    db.seteaza_status(b.id, "respins")
    with pytest.raises(intalniri.Eroare, match="respins"):
        intalniri.start(b.id, acum=1000.0)                      # nu poate arăta QR
    s = intalniri.start(a.id, acum=1000.0)
    with pytest.raises(intalniri.Eroare, match="respins"):      # nu poate scana QR-ul altcuiva
        intalniri.alatura(s["session_id"], b.id, "1", b.semneaza(s, a.pk, b.pk, "1"), acum=1001.0)
    with pytest.raises(intalniri.Eroare, match="respins"):      # nu poate lovi telefoanele
        ciocnire.atinge(b.id, acum=1002.0)
    assert db.toate_intalnirile() == []
    assert intalniri.profil(b.id)["respins"] is True
    _, r = intalnire(a, c)                                      # ceilalți merg normal
    assert r["stare"] == "acceptat"


def test_respins_intre_semnaturi_e_oprit_la_confirmare():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    s = intalniri.start(a.id, acum=1000.0)
    intalniri.alatura(s["session_id"], b.id, "1", b.semneaza(s, a.pk, b.pk, "1"), acum=1001.0)
    db.seteaza_status(b.id, "respins")                          # a picat o provocare chiar acum
    st = intalniri.stare_sesiune(s["session_id"])
    with pytest.raises(intalniri.Eroare, match="respins"):
        intalniri.confirma(s["session_id"], a.semneaza(s, a.pk, b.pk, st["ts"]), acum=1002.0)
    assert db.toate_intalnirile() == []


def test_radacina_nu_e_blocata_niciodata():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    db.seteaza_radacina(a.id, True); db.seteaza_status(a.id, "respins")
    _, r = intalnire(a, b)
    assert r["stare"] == "acceptat"
