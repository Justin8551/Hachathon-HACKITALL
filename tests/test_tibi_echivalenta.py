"""Echivalența cu simularea: pe un oraș mic exportat din sim/final_registru.py, motorul trebuie să verifice
exact aceleași telefoane, în fiecare zi, ca registrul simulării (ordinea „sosire”, încredere parțială).

Diferențele de reguli față de simulare sunt oprite aici, ca să se compare aceeași regulă:
  - decizia 4: în simulare, listele vin de la toate telefoanele cinstite, nu doar de la verificați, și nu e cerut
    un minim de 3 martori (formularea B e îndeplinită de la sine: un martor aude doar telefoane cu care are întâlnire);
  - decizia 5: regula nouă pentru sponsori (3 verificați în 7 zile) nu există în simulare.
Fișierul se regenerează cu: python3 sim/export_echivalenta.py
"""
import gzip
import json
import os

import pytest

from app.rules import constante as C
from app.rules.engine import evaluate
from app.rules.model import Stare, Telefon, Intalnire, ListaAuz

DATE = os.path.join(os.path.dirname(__file__), "data", "oras_mic.json.gz")


def _id(d):
    return f"d{d:05d}"      # ordinea de text = ordinea numerică din simulare


@pytest.mark.skipif(not os.path.exists(DATE), reason="lipsește tests/data/oras_mic.json.gz")
def test_echivalenta_cu_final_registru(monkeypatch):
    monkeypatch.setattr(C, "MERGE_DOAR_MARTORI_VERIFICATI", False)
    monkeypatch.setattr(C, "MERGE_MIN_MARTORI", 1)
    monkeypatch.setattr(C, "MIN_MARTORI_SPONSOR", 0)
    with gzip.open(DATE, "rt") as f:
        d = json.load(f)
    telefoane = [Telefon(_id(k), b) for k, b in enumerate(d["buletin"])]
    toate = [Intalnire(_id(a), _id(b), z, h) for a, b, z, h in d["intalniri"]]
    liste = [ListaAuz(_id(m), z, h, tuple(_id(x) for x in aud)) for m, z, h, aud in d["liste"]]
    stare = Stare(telefoane=telefoane, intalniri=[], liste_auz=[], radacini={_id(s) for s in d["radacini"]})
    diferente = {}
    for zi in range(d["zile"]):
        stare.intalniri = [m for m in toate if m.zi <= zi]
        stare.liste_auz = [L for L in liste if L.zi <= zi]
        rez = evaluate(stare, zi)
        stare.sponsorizari = stare.sponsorizari + rez.sponsorizari_noi
        stare.verificati_din = {**stare.verificati_din, **rez.verificati_noi}
        stare.fara_continuitate_zile = rez.fara_continuitate_zile
        motor = {t for t, r in rez.identitate_a.items() if rez.status[r] in ("partial", "deplin")}
        sim = {_id(x) for x in d["verificati_sim"][str(zi)]}
        if motor != sim:
            diferente[zi] = (sorted(motor - sim)[:5], sorted(sim - motor)[:5], len(motor ^ sim))
    assert not diferente, diferente
