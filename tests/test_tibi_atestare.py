"""Atestarea semnată pentru site-uri (app/rules/atestare.py): emitere, verificare, pseudonime."""
import copy

import pytest

from app.rules import atestare as A

SECRET = b"secret-de-test-pentru-pseudonime"
ACUM = 1_780_000_000


@pytest.fixture(scope="module")
def cheie():
    return A.genereaza_cheie()


@pytest.fixture(scope="module")
def chei(cheie):
    j = A.jwk_public(cheie)
    return {j["kid"]: j}


def emite(cheie, status="deplin", ident="Ana", site="forum.exemplu.ro", nonce="n-123", acum=ACUM, **kw):
    return A.emite(cheie, status, ident, site, nonce, SECRET, acum, **kw)


def test_o_atestare_corecta_trece(cheie, chei):
    ok, motiv, mesaj = A.verifica(emite(cheie), chei, "forum.exemplu.ro", "n-123", ACUM + 10)
    assert ok and motiv == "OK"
    assert mesaj["status"] == "deplin" and mesaj["site"] == "forum.exemplu.ro" and mesaj["v"] == 1


def test_site_ul_nu_primeste_decat_campurile_publice(cheie):
    mesaj = emite(cheie)["mesaj"]
    assert set(mesaj) == {"emis_la", "expira_la", "kid", "nonce", "site", "status", "sub", "v"}
    assert "Ana" not in str(mesaj)                      # identitatea reală nu apare


def test_alt_site_cade(cheie, chei):
    ok, motiv, _ = A.verifica(emite(cheie), chei, "alt-site.ro", "n-123", ACUM + 10)
    assert not ok and motiv == "SITE"


def test_site_ul_se_compara_fara_majuscule_si_spatii(cheie, chei):
    ok, motiv, _ = A.verifica(emite(cheie, site="  Forum.Exemplu.RO "), chei, "FORUM.exemplu.ro", "n-123", ACUM + 10)
    assert ok, motiv


def test_alt_nonce_cade(cheie, chei):
    ok, motiv, _ = A.verifica(emite(cheie), chei, "forum.exemplu.ro", "n-ALTUL", ACUM + 10)
    assert not ok and motiv == "NONCE"


def test_expirata_cade(cheie, chei):
    ok, motiv, _ = A.verifica(emite(cheie), chei, "forum.exemplu.ro", "n-123", ACUM + 300)
    assert not ok and motiv == "EXPIRAT"
    assert A.verifica(emite(cheie), chei, "forum.exemplu.ro", "n-123", ACUM + 299)[0]


def test_emisa_in_viitor_departe_cade(cheie, chei):
    ok, motiv, _ = A.verifica(emite(cheie, acum=ACUM + 1000), chei, "forum.exemplu.ro", "n-123", ACUM)
    assert not ok and motiv == "DIN_VIITOR"
    assert A.verifica(emite(cheie, acum=ACUM + 30), chei, "forum.exemplu.ro", "n-123", ACUM)[0]   # în toleranță


def test_statusul_nu_se_poate_umfla(cheie, chei):
    """Un om „gri” care schimbă statusul în „deplin” strică semnătura."""
    at = emite(cheie, status="gri")
    fals = copy.deepcopy(at)
    fals["mesaj"]["status"] = "deplin"
    ok, motiv, _ = A.verifica(fals, chei, "forum.exemplu.ro", "n-123", ACUM + 10)
    assert not ok and motiv == "SEMNATURA"


def test_semnatura_unei_alte_chei_cade(chei):
    alta = A.genereaza_cheie()
    at = emite(alta)
    at["mesaj"]["kid"] = next(iter(chei))               # se dă drept cheia serverului
    # semnătura s-a făcut pe alt mesaj (cu kid-ul real al cheii false), deci nu se potrivește
    ok, motiv, _ = A.verifica(at, chei, "forum.exemplu.ro", "n-123", ACUM + 10)
    assert not ok and motiv == "SEMNATURA"


def test_kid_necunoscut(cheie):
    ok, motiv, _ = A.verifica(emite(cheie), {}, "forum.exemplu.ro", "n-123", ACUM + 10)
    assert not ok and motiv == "KID_NECUNOSCUT"


def test_gunoi_nu_arunca_exceptii(chei):
    for prost in (None, {}, {"mesaj": 1, "semnatura": "x"}, {"mesaj": {}, "semnatura": ""}, "text", [1, 2]):
        ok, motiv, _ = A.verifica(prost, chei, "forum.exemplu.ro", "n", ACUM)
        assert not ok and motiv == "FORMAT"


def test_versiune_necunoscuta(cheie, chei):
    at = emite(cheie)
    at["mesaj"]["v"] = 2
    ok, motiv, _ = A.verifica(at, chei, "forum.exemplu.ro", "n-123", ACUM + 10)
    assert not ok and motiv == "VERSIUNE"


def test_pragul_cerut_de_site(cheie, chei):
    parțial = emite(cheie, status="partial")
    assert A.verifica(parțial, chei, "forum.exemplu.ro", "n-123", ACUM + 10, status_minim="partial")[0]
    ok, motiv, _ = A.verifica(parțial, chei, "forum.exemplu.ro", "n-123", ACUM + 10, status_minim="deplin")
    assert not ok and motiv == "STATUS_INSUFICIENT"
    ok, motiv, _ = A.verifica(emite(cheie, status="respins"), chei, "forum.exemplu.ro", "n-123", ACUM + 10,
                              status_minim="gri")
    assert not ok and motiv == "STATUS_INSUFICIENT"


def test_ordinea_statusurilor():
    assert A.status_ok("deplin", "partial") and A.status_ok("partial", "partial")
    assert not A.status_ok("gri", "partial") and not A.status_ok("respins", "gri")
    assert not A.status_ok("ceva", "gri")


def test_pseudonimul_e_stabil_pe_un_site_si_diferit_intre_site_uri():
    a1 = A.pseudonim(SECRET, "Ana", "forum.exemplu.ro")
    assert a1 == A.pseudonim(SECRET, "Ana", "FORUM.exemplu.ro ")
    assert a1 != A.pseudonim(SECRET, "Ana", "banca.ro")            # nu poate fi urmărită între site-uri
    assert a1 != A.pseudonim(SECRET, "Ion", "forum.exemplu.ro")    # oameni diferiți, pseudonime diferite
    assert a1 != A.pseudonim(b"alt-secret", "Ana", "forum.exemplu.ro")
    assert a1.startswith("u_") and len(a1) == 34


def test_fara_secret_nu_se_emite(cheie):
    with pytest.raises(ValueError):
        A.emite(cheie, "deplin", "Ana", "forum.exemplu.ro", "n", b"", ACUM)


@pytest.mark.parametrize("kw", [dict(status="VIP"), dict(site="  "), dict(nonce=""), dict(nonce="x" * 129),
                                dict(valabil=0)])
def test_intrari_invalide_la_emitere(cheie, kw):
    with pytest.raises(ValueError):
        emite(cheie, **kw)


def test_cheia_se_poate_salva_si_reincarca_in_pem(cheie):
    din_pem = A.cheie_din_pem(A.cheie_in_pem(cheie))
    assert A.jwk_public(din_pem) == A.jwk_public(cheie)
    cu_cheia_noua = emite(din_pem)
    j = A.jwk_public(cheie)
    assert A.verifica(cu_cheia_noua, {j["kid"]: j}, "forum.exemplu.ro", "n-123", ACUM + 10)[0]


def test_o_cheie_care_nu_e_p256_se_refuza():
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization
    alta = ec.generate_private_key(ec.SECP384R1())
    pem = alta.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())
    with pytest.raises(ValueError):
        A.cheie_din_pem(pem)


def test_verificarea_nu_are_nevoie_de_cheia_privata(cheie):
    """Site-ul are doar JWK-ul public, citit din pagina serverului."""
    jwk = A.jwk_public(cheie)
    assert set(jwk) == {"kty", "crv", "x", "y", "kid", "use", "alg"} and "d" not in jwk
    assert A.verifica(emite(cheie), {jwk["kid"]: dict(jwk)}, "forum.exemplu.ro", "n-123", ACUM + 10)[0]


def test_mesajul_canonic_nu_depinde_de_ordinea_cheilor():
    assert A.canonic({"b": 1, "a": 2}) == A.canonic({"a": 2, "b": 1}) == b'{"a":2,"b":1}'
