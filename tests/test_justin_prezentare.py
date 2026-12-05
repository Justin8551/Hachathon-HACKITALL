"""Modul prezentare: cifrele și propozițiile pentru proiector vin din datele reale."""
from app import db, delegare, prezentare, provocare, rules_adapter
from tests.test_justin_intalniri import Telefon
from tests.test_justin_provocare import intalnire_la


def test_cifrele_salii():
    a, b, c = Telefon("Ana"), Telefon("Bogdan"), Telefon("Cosmin")
    db.seteaza_radacina(a.id, True); db.seteaza_radacina(b.id, True)
    intalnire_la(c, a, 1000.0); intalnire_la(c, b, 1010.0)
    rules_adapter.recalculeaza()
    d = prezentare.date()
    assert d["oameni"] == 3 and d["intalniri"] == 2
    assert sum(d["status"].values()) == 3 and d["status"]["deplin"] >= 2
    assert d["verificati"] == d["status"]["partial"] + d["status"]["deplin"]
    assert d["provocari"]["active"] == [] and d["agenti"]["actiuni"] == 0


def test_propozitiile_folosesc_numele_nu_id_urile():
    a, b = Telefon("Ana"), Telefon("Bogdan")
    intalnire_la(a, b, 1000.0)
    texte = [e["text"] for e in prezentare.evenimente()]
    assert any("Ana" in t and "Bogdan" in t and "semnată" in t for t in texte)
    assert not any("d_" in t for t in texte)


def test_repetarile_se_strang():
    a = Telefon("Ana")
    for _ in range(4):
        db.log_decizie("DELEGARE_ACCEPTATA", "agent", f"„vot” în numele lui {a.id}", 1)
    e = prezentare.evenimente()[0]
    assert e["n"] == 4 and e["text"] == "Agent AI: vot în numele lui Ana"


def test_provocarea_activa_apare_cu_nume():
    m1, m2, x1, x2 = (Telefon(n) for n in ("M1", "M2", "X1", "X2"))
    provocare.porneste([x1.id, x2.id])
    d = prezentare.date()
    assert sorted(d["provocari"]["active"][0]["grup"]) == ["X1", "X2"]
    assert d["provocari"]["active"][0]["secunde"] > 50
    assert d["evenimente"][0]["tip"] == "alerta" and "X1" in d["evenimente"][0]["text"]


def test_botii_opriti_la_intrare_se_numara():
    from app import crypto, intalniri
    jwk = crypto.jwk_din_cheie(crypto.cheie_noua().public_key())
    for capcana, durata in (("spam", 5000), ("", 100)):
        try:
            intalniri.inscriere(jwk, "bot", True, capcana, durata)
        except intalniri.Eroare:
            pass
    assert prezentare.date()["boti_opriti"] == 2


def test_linkul_pentru_qr(monkeypatch):
    monkeypatch.setattr(prezentare, "_din_cloudflared", lambda: None)
    prezentare._ultimul_tunel["url"] = None
    assert "pornește tunelul" in prezentare.link_public("localhost:8000")["sursa"]
    prezentare.tine_minte_gazda("abc-def.trycloudflare.com", "https")
    assert prezentare.link_public("localhost:8000")["url"] == "https://abc-def.trycloudflare.com/phone"
    monkeypatch.setattr(prezentare, "_din_cloudflared", lambda: "https://nou-nou.trycloudflare.com")
    assert prezentare.link_public("localhost:8000")["url"] == "https://nou-nou.trycloudflare.com/phone"
    assert prezentare.link_public("x-y.trycloudflare.com")["url"] == "https://x-y.trycloudflare.com/phone"
    monkeypatch.setenv("PUBLIC_URL", "https://manual.example/")
    assert prezentare.link_public("localhost:8000")["url"] == "https://manual.example/phone"
