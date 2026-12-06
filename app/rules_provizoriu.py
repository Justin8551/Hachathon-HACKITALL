"""Motor de reguli PROVIZORIU (Justin), până vine motorul real al lui Tibi în app/rules/engine.py.

Respectă aceeași interfață (contractul 5): evaluate(stare, zi) -> Rezultat.
Aplică doar o parte din reguli, suficient pentru demo:
  - rădăcinile sunt „deplin”;
  - R4: verificat dacă te-au întâlnit >= 2 identități deja verificate;
  - R8: sponsorii sunt cei 2 martori cu cel mai mult buget (3 la 30 de zile), aleși automat (decizia 5);
  - R10: fără buletin, contează doar martorii întâlniți în >= 3 zile diferite;
  - R9: „deplin” după PROBA zile de la prima întâlnire, altfel „partial”;
  - decizia 2: cine a fost verificat rămâne verificat;
  - provocarea simultană eșuată: grupul e un singur corp, rămâne identitatea cu cea mai multă încredere
    (aleasă când pică provocarea: status, buletin, ordinea înscrierii), restul „respins”.
NU aplică: R3 contopirea, R5 SybilRank, R6 continuitatea, R7 complementaritatea. Acelea sunt în motorul lui Tibi.
"""
from collections import defaultdict
from dataclasses import dataclass, field

BUDGET, BUDGET_PERIOD, NAS_DAYS = 3, 30, 3


@dataclass
class Stare:
    telefoane: list                      # [(id, buletin: bool)]
    intalniri: list                      # [(a, b, zi, ora)]
    liste_auz: list = field(default_factory=list)
    radacini: set = field(default_factory=set)
    sponsorizari: list = field(default_factory=list)       # [(martor, fin, zi)]
    verificati_din: dict = field(default_factory=dict)     # {id: zi}
    fara_continuitate_zile: dict = field(default_factory=dict)
    grupuri_provocare_esuata: list = field(default_factory=list)
    pastrati: set = field(default_factory=set)
    garantii_nas: set = field(default_factory=set)   # (nas, fin): nașul garantează de acum, fără cele NAS_DAYS zile   # din fiecare grup picat: cine rămâne (decis la închiderea provocării)


@dataclass
class Rezultat:
    status: dict
    cod: dict
    identitate_a: dict
    sponsorizari_noi: list
    verificati_noi: dict


def evaluate(stare: Stare, zi: int, proba: int = 14) -> Rezultat:
    buletin = dict(stare.telefoane)
    ordine = {t: i for i, (t, _) in enumerate(stare.telefoane)}
    respinsi = set()
    for grup in stare.grupuri_provocare_esuata:
        membri = sorted((t for t in grup if t in buletin), key=lambda t: ordine[t])
        ramane = next((t for t in membri if t in stare.pastrati), membri[0] if membri else None)
        respinsi |= {t for t in membri if t != ramane and t not in stare.radacini}
    martori = defaultdict(set)
    zile_pereche = defaultdict(set)
    prima = {}
    for a, b, z, _ in stare.intalniri:
        if a in respinsi or b in respinsi:
            continue
        martori[a].add(b); martori[b].add(a)
        zile_pereche[frozenset((a, b))].add(z)
        prima[a] = min(prima.get(a, z), z); prima[b] = min(prima.get(b, z), z)

    folosit = defaultdict(int)
    for m, _, z in stare.sponsorizari:
        if z > zi - BUDGET_PERIOD:
            folosit[m] += 1

    def buget(m):
        return BUDGET - folosit[m]

    verificati = (set(stare.radacini) | set(stare.verificati_din)) - respinsi
    verificati_noi, spons_noi, cod = {}, [], {}
    schimbat = True
    while schimbat:
        schimbat = False
        candidati = sorted((t for t in buletin if t not in verificati and t not in respinsi), key=lambda t: (prima.get(t, 10**9), t))
        for t in candidati:
            vw = martori[t] & verificati
            if not buletin[t]:
                vw = {m for m in vw if len(zile_pereche[frozenset((t, m))]) >= NAS_DAYS or (m, t) in stare.garantii_nas}
            if len(vw) < 2:
                cod[t] = "ASTEAPTA_NASI" if not buletin[t] else "ASTEAPTA_MARTORI"
                continue
            sponsori = sorted((m for m in vw if buget(m) > 0), key=lambda m: (-buget(m), m))[:2]
            if len(sponsori) < 2:
                cod[t] = "ASTEAPTA_BUGET"
                continue
            for m in sponsori:
                folosit[m] += 1
                spons_noi.append((m, t, zi))
            verificati.add(t); verificati_noi[t] = zi; schimbat = True

    status = {}
    for t in buletin:
        if t in stare.radacini:
            status[t], cod[t] = "deplin", "VERIFICAT_RADACINA"
        elif t in respinsi:
            status[t], cod[t] = "respins", "RESPINS_PROVOCARE"
        elif t in verificati:
            if prima.get(t, zi) <= zi - proba:
                status[t], cod[t] = "deplin", "VERIFICAT_DEPLIN"
            else:
                status[t], cod[t] = "partial", "VERIFICAT_PARTIAL_PROBA"
        else:
            status[t] = "gri"
            cod.setdefault(t, "ASTEAPTA_MARTORI")
    return Rezultat(status, cod, {t: t for t in buletin}, spons_noi, verificati_noi)
