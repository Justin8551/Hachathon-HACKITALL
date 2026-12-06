"""Aylin, pasul 2: pagina /demo si datele false servite de app/routers/demo.py.

Rulare (din radacina repo-ului):  python3 -m pytest -q tests/test_aylin_demo.py
Nu depinde de app/main.py (al lui Justin): construieste o aplicatie mica doar cu routerul /demo.
"""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import demo

app = FastAPI()
app.include_router(demo.router)
client = TestClient(app)


def test_pagina_demo():
    r = client.get("/demo")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    html = r.text
    # cerintele de la pasul 2
    assert "cdnjs.cloudflare.com/ajax/libs/vis-network" in html
    assert "Orașul: rulare înregistrată a modelului (simulat)" in html
    assert "Oamenii din sală: live" in html
    assert "Derulează zilele" in html
    for buton in ("Boți", "Cărăuși", "Martori plătiți", "Două vieți"):
        assert buton in html
    for url in ("/sim/replay/meta", "/sim/replay/", "/admin/decizii.json", "/demo/mock/"):
        assert url in html
    assert 'get("mock") === "1"' in html


def test_pagina_noua_intro_si_roata():
    html = client.get("/demo").text
    # intro cu omul din triunghiuri, tranzitia si roata cu zile (designul nou)
    assert "Pornește simularea" in html
    assert 'id="swarm"' in html and 'id="dial"' in html and 'id="panel"' in html
    assert "↺ Înapoi la intro" in html
    assert 'get("intro") === "0"' in html


def test_buton_sala_live():
    html = client.get("/demo").text
    # sala live s-a mutat pe /prezentare (pagina lui Justin); in /demo ramane doar butonul spre ea
    assert 'id="salaLink"' in html and 'href="/prezentare"' in html and "Sala · live" in html
    assert 'location.href = "/prezentare"' in html          # tasta S
    for vechi in ("drawSalaZone", 'id="salaCard"', "qrcodejs", "/graf.json"):
        assert vechi not in html                             # fara sala veche si fara cereri inutile


def test_mock_servit():
    r = client.get("/demo/mock/graf.json")
    assert r.status_code == 200 and r.json()["nodes"]
    r = client.get("/demo/mock/replay_ziua_01.json")
    assert r.status_code == 200 and r.json()["zi"] == 1
    assert client.get("/demo/mock/replay_meta.json").json()["zile"] == 21


def test_mock_nu_iese_din_folder():
    assert client.get("/demo/mock/nu_exista.json").status_code == 404
    assert client.get("/demo/mock/..%2Fdemo.html").status_code == 404
    assert client.get("/demo/mock/demo.html").status_code == 404