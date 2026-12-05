"""Aylin, pasul 1: datele false din app/static/mock/ respecta contractele 2, 3 si 4 din 00_context_comun.md.

Rulare (din radacina repo-ului):  python3 -m pytest -q tests/test_aylin_mock.py
"""
import json
from pathlib import Path

import pytest

MOCK = Path(__file__).resolve().parent.parent / "app" / "static" / "mock"
STATUSURI = {"gri", "partial", "deplin", "respins"}          # contractul 1


def load(name):
    with open(MOCK / name, encoding="utf-8") as f:
        return json.load(f)


def test_toate_fisierele_exista():
    lipsa = [n for n in ["replay_meta.json", "graf.json", "decizii.json"] +
             [f"replay_ziua_{z:02d}.json" for z in range(1, 22)] if not (MOCK / n).is_file()]
    assert not lipsa, f"lipsesc: {lipsa} (ruleaza: python3 scripts/gen_mock.py)"


def test_replay_meta_contract3():
    m = load("replay_meta.json")
    assert {"zile", "seed", "sursa"} <= m.keys()
    assert m["zile"] == 21 and isinstance(m["seed"], int) and isinstance(m["sursa"], str)


@pytest.mark.parametrize("zi", range(1, 22))
def test_replay_zi_contract3(zi):
    r = load(f"replay_ziua_{zi:02d}.json")
    assert r["zi"] == zi and isinstance(r["seed"], int)
    ids = set()
    for n in r["nodes"]:
        assert {"id", "kind", "status", "atac"} <= n.keys()
        assert n["kind"] in ("om", "atac")
        assert n["status"] in STATUSURI
        assert (n["atac"] is None) == (n["kind"] == "om")
        assert n["id"] not in ids, f"id dublat: {n['id']}"
        ids.add(n["id"])
    for e in r["edges"]:
        assert e.keys() == {"a", "b"} and e["a"] in ids and e["b"] in ids
    assert {"oameni_verificati_pct", "telefoane_false", "identitati_obtinute", "corpuri_folosite"} <= r["metrici"].keys()


def test_replay_continut_cerut_la_pasul_1():
    z1, z21 = load("replay_ziua_01.json"), load("replay_ziua_21.json")
    oameni = [n for n in z21["nodes"] if n["kind"] == "om"]
    assert 280 <= len(oameni) <= 320                                    # ~300 de oameni
    st1 = {n["id"]: n["status"] for n in z1["nodes"]}
    trecuti = [n for n in oameni if st1[n["id"]] == "gri" and n["status"] == "deplin"]
    assert len(trecuti) > 200                                           # gri -> deplin
    assert any(n["status"] == "partial" for n in load("replay_ziua_05.json")["nodes"] if n["kind"] == "om")
    boti = [n for n in z21["nodes"] if n["atac"] == "A_boti_server"]
    assert len(boti) == 40 and all(n["status"] == "respins" for n in boti)
    car = [n for n in z21["nodes"] if n["atac"] == "K_carausi"]
    assert len(car) == 25 and sum(n["status"] == "deplin" for n in car) == 5   # 5 carausi, cate un telefon deplin


def test_graf_contract2():
    g = load("graf.json")
    assert isinstance(g["zi"], int)
    ids = set()
    for n in g["nodes"]:
        assert {"id", "label", "kind", "status", "radacina"} <= n.keys()
        assert n["kind"] == "real" and n["status"] in STATUSURI and isinstance(n["radacina"], bool)
        ids.add(n["id"])
    assert sum(n["radacina"] for n in g["nodes"]) == 3                  # 3 radacini
    assert sum(not n["radacina"] and n["label"] != "bot" for n in g["nodes"]) == 4   # + 4 oameni reali
    for e in g["edges"]:
        assert e.keys() == {"a", "b", "kind"} and e["kind"] in ("semnat", "respins")
        assert e["a"] in ids and e["b"] in ids
    assert sum(e["kind"] == "respins" for e in g["edges"]) == 1        # o muchie respinsa


def test_decizii_contract4():
    d = load("decizii.json")
    assert 1 <= len(d) <= 50
    for x in d:
        assert x.keys() == {"ts", "zi", "cod", "subiect", "detalii"}
        assert len(x["ts"]) == 19 and x["ts"][10] == "T"
        assert x["cod"].isupper()
    assert any(x["cod"] == "INTALNIRE_RESPINSA_SEMNATURA" for x in d)
