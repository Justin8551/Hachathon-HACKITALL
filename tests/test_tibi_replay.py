"""Replay-ul orașului respectă contractul 3 și se potrivește cu CSV-ul din document."""
import csv
import json
import os

import pytest

SIM = os.path.join(os.path.dirname(__file__), "..", "sim")
REPLAY = os.path.join(SIM, "replay")
STATUS = {"gri", "partial", "deplin", "respins"}


def _zi(z):
    with open(os.path.join(REPLAY, f"ziua_{z:02d}.json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.mark.skipif(not os.path.exists(os.path.join(REPLAY, "meta.json")), reason="rulează sim/export_replay.py")
def test_replay_respecta_contractul():
    with open(os.path.join(REPLAY, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    assert meta["zile"] == 21 and meta["seed"] == 201 and "final.py v5" in meta["sursa"]
    for z in range(1, meta["zile"] + 1):
        assert os.path.getsize(os.path.join(REPLAY, f"ziua_{z:02d}.json")) < 2_000_000
        d = _zi(z)
        assert d["zi"] == z and d["seed"] == 201
        ids = {n["id"] for n in d["nodes"]}
        assert all(n["status"] in STATUS and n["kind"] in ("om", "atac") for n in d["nodes"])
        assert all((n["atac"] is None) == (n["kind"] == "om") for n in d["nodes"])
        assert len(d["edges"]) <= 3000 and all(e["a"] in ids and e["b"] in ids for e in d["edges"])
        assert {"oameni_verificati_pct", "telefoane_false", "identitati_obtinute", "corpuri_folosite"} <= set(d["metrici"])
        assert d["metrici"]["telefoane_false"] == 2045


@pytest.mark.skipif(not os.path.exists(os.path.join(REPLAY, "meta.json")), reason="rulează sim/export_replay.py")
def test_ziua_21_egala_cu_csv():
    rand = next(r for r in csv.DictReader(open(os.path.join(SIM, "rezultate_21_zile_proba14.csv")))
                if r["seed"] == "201" and r["varianta"] == "reguli+buget_fini+proba")
    m = _zi(21)["metrici"]
    assert m["oameni_verificati_pct"] == float(rand["oameni_verificati_pct"])
    assert m["identitati_peste_corpuri"] == int(rand["identitati_peste_corpuri"])


def test_router_sim():
    fastapi = pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from app.routers.sim import router
    app = fastapi.FastAPI()
    app.include_router(router)
    c = TestClient(app)
    assert c.get("/sim/replay/meta").json()["zile"] == 21
    assert c.get("/sim/replay/5").json()["zi"] == 5
    assert c.get("/sim/replay/99").status_code == 404
