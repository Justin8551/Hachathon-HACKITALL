from app import crypto


def _mesaj():
    return crypto.mesaj_canonic({"session_id": "s1", "nonce": "n1", "pk_a": "x.y", "pk_b": "u.v", "ts": "123"})


def test_mesajul_canonic_nu_depinde_de_ordine():
    a = crypto.mesaj_canonic({"b": 1, "a": "ș"})
    b = crypto.mesaj_canonic({"a": "ș", "b": 1})
    assert a == b == '{"a":"ș","b":1}'.encode()


def test_semnatura_valida():
    k = crypto.cheie_noua()
    jwk = crypto.jwk_din_cheie(k.public_key())
    assert crypto.verifica(jwk, _mesaj(), crypto.semneaza(k, _mesaj()))


def test_semnatura_pe_alt_mesaj():
    k = crypto.cheie_noua()
    jwk = crypto.jwk_din_cheie(k.public_key())
    alt = crypto.mesaj_canonic({"session_id": "s2"})
    assert not crypto.verifica(jwk, _mesaj(), crypto.semneaza(k, alt))


def test_semnatura_cu_alta_cheie():
    k1, k2 = crypto.cheie_noua(), crypto.cheie_noua()
    assert not crypto.verifica(crypto.jwk_din_cheie(k1.public_key()), _mesaj(), crypto.semneaza(k2, _mesaj()))


def test_format_gresit_nu_crapa():
    jwk = crypto.jwk_din_cheie(crypto.cheie_noua().public_key())
    assert not crypto.verifica(jwk, _mesaj(), "nu-e-semnatura")
    assert not crypto.verifica({"kty": "RSA"}, _mesaj(), "abc")
    assert not crypto.verifica(jwk, _mesaj(), crypto.b64u_enc(b"\x00" * 70))


def test_semnatura_raw_are_64_bytes():
    k = crypto.cheie_noua()
    assert len(crypto.b64u_dec(crypto.semneaza(k, _mesaj()))) == 64


def test_token_buletin():
    t = crypto.emite_token_buletin("d_1")
    assert crypto.verifica_token_buletin(t, "d_1")
    assert not crypto.verifica_token_buletin(t, "d_2")
    assert not crypto.verifica_token_buletin("stricat", "d_1")
