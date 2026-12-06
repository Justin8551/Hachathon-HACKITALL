"""Provocarea simultană (propusă în document, aici live).

Pornește SINGURĂ (detecteaza): când două telefoane au fost atinse de aceiași martori (cel puțin SUSPECT_MARTORI),
de fiecare dată una imediat după alta (nimeni între ele) și la cel mult SUSPECT_SECUNDE —
tiparul unui om care umblă cu două telefoane. Doi prieteni reali prinși așa trec ușor: fiecare merge la alt martor.
Adminul nu face nimic; butonul din /admin e doar rezervă.
În următoarele DURATA secunde, FIECARE telefon din grup trebuie să aibă o întâlnire acceptată
(prin atingere sau QR) cu un martor verificat, iar martorii trebuie să fie DIFERIȚI și din afara grupului.
Un om cu două telefoane nu poate fi în fața a doi martori diferiți în același minut.
Rezultat: PROVOCARE_TRECUTA, sau PROVOCARE_ESUATA -> grupul e tratat ca un singur corp
(motorul păstrează primul telefon înscris și le respinge pe celelalte).
"""
import secrets
import time

from app import clock, config, db, graf

DURATA = 60.0
SUSPECT_SECUNDE = 120.0   # cele două atingeri la același martor, la cel mult 2 minute una de alta
SUSPECT_MARTORI = 2       # ... la cel puțin atâția martori diferiți


def _verificati() -> set:
    v = {k for k, r in db.toti_verificatii().items() if r["nivel"] in ("partial", "deplin")}
    return v | {t["id"] for t in db.toate_telefoanele() if t["radacina"]}


def porneste(grup: list, acum: float | None = None, motiv: str = "pornită de admin") -> dict:
    acum = time.time() if acum is None else acum
    grup = sorted(set(grup))
    if len(grup) < 2:
        raise ValueError("provocarea are nevoie de cel puțin două telefoane")
    for t in grup:
        if not db.get_telefon(t):
            raise ValueError(f"telefon necunoscut: {t}")
    cod = secrets.token_hex(3).upper()
    pid = db.adauga_provocare(cod, acum, acum + DURATA, grup)
    db.log_decizie("PROVOCARE_PORNITA", ",".join(grup),
                   f"{motiv}; fiecare telefon trebuie atins de un martor verificat diferit în {int(DURATA)} s",
                   clock.zi_curenta())
    return {"id": pid, "cod": cod, "grup": grup, "termen": acum + DURATA}


def auto_activ() -> bool:
    v = db.get_meta("provocare_auto")
    return config.provocare_auto_implicit() if v is None else v == "1"


def seteaza_auto(activ: bool) -> None:
    db.set_meta("provocare_auto", "1" if activ else "0")


def detecteaza(acum: float | None = None) -> list:
    """Găsește perechile suspecte și pornește singur provocarea (o singură dată pe pereche).
    Se poate opri din /admin (de ex. cât intră publicul, când mulți stau la coadă la aceleași rădăcini)."""
    if not auto_activ():
        return []
    telefoane = {t["id"]: t for t in db.toate_telefoanele()}
    verif = db.toti_verificatii()
    exclusi = {i for i, t in telefoane.items() if t["radacina"]} | {k for k, v in verif.items() if v["nivel"] == "respins"}
    deja = {frozenset(p) for pr in db.provocari() for p in _perechi(pr["grup"])}
    atinsi = {}                      # martor -> [(telefon, t)]
    for i in db.intalniri_cu_timp():
        for t, m in ((i["a"], i["b"]), (i["b"], i["a"])):
            atinsi.setdefault(m, []).append((t, i["t"]))
    martori_comuni = {}              # pereche -> {martori}
    for m, lista in atinsi.items():
        lista.sort(key=lambda e: e[1])
        # doar atingeri CONSECUTIVE la același martor (nimeni altcineva între ele): așa nu prindem toată coada din sală
        for (x, tx), (y, ty) in zip(lista, lista[1:]):
            if x != y and ty - tx <= SUSPECT_SECUNDE and x not in exclusi and y not in exclusi:
                martori_comuni.setdefault(frozenset((x, y)), set()).add(m)
    pornite = []
    for pereche, martori in sorted(martori_comuni.items(), key=lambda kv: sorted(kv[0])):
        if len(martori) >= SUSPECT_MARTORI and pereche not in deja and pereche <= telefoane.keys():
            pornite.append(porneste(sorted(pereche), acum, motiv=f"automat: aceiași {len(martori)} martori, la câteva secunde distanță"))
            deja.add(pereche)
    return pornite


RANG = {"deplin": 3, "partial": 2, "gri": 1, "respins": 0}


def pastreaza(grup: list) -> str:
    """Din grup rămâne identitatea cu cea mai multă încredere: status, apoi buletin, apoi cea înscrisă prima."""
    telefoane = db.toate_telefoanele()
    ordine = {t["id"]: i for i, t in enumerate(telefoane)}
    dupa_id = {t["id"]: t for t in telefoane}
    verif = db.toti_verificatii()
    membri = [t for t in grup if t in dupa_id]
    return min(membri, key=lambda t: (-RANG.get(graf.status_telefon(dupa_id[t], verif), 1),
                                      -int(bool(dupa_id[t]["buletin"])), ordine[t]))


def _perechi(grup: list) -> list:
    return [(a, b) for i, a in enumerate(grup) for b in grup[i + 1:]]


def _martori_confirmare(p: dict, verificati: set) -> dict:
    """Pentru fiecare telefon din grup: martorii verificați din afara grupului cu care s-a întâlnit în fereastră."""
    start, termen, grup = p["raspunsuri"]["start"], p["termen"], set(p["grup"])
    martori = {t: set() for t in grup}
    for i in db.intalniri_cu_timp():
        if not (start <= i["t"] <= termen):
            continue
        for t, m in ((i["a"], i["b"]), (i["b"], i["a"])):
            if t in grup and m not in grup and m in verificati:
                martori[t].add(m)
    return martori


def _distincti(martori: dict) -> dict | None:
    """Caută câte un martor DIFERIT pentru fiecare telefon (potrivire simplă, grupurile sunt mici)."""
    ordine = sorted(martori, key=lambda t: len(martori[t]))
    ales = {}

    def caut(i):
        if i == len(ordine):
            return True
        t = ordine[i]
        for m in sorted(martori[t]):
            if m not in ales.values():
                ales[t] = m
                if caut(i + 1):
                    return True
                del ales[t]
        return False

    return dict(ales) if caut(0) else None


def evalueaza(acum: float | None = None) -> list:
    """Închide provocările active: trecută imediat ce toți au martori diferiți, eșuată la termen."""
    acum = time.time() if acum is None else acum
    verificati = _verificati()
    inchise = []
    for p in db.provocari("activa"):
        potrivire = _distincti(_martori_confirmare(p, verificati))
        if potrivire:
            db.inchide_provocare(p["id"], "trecuta", {**p["raspunsuri"], "martori": potrivire})
            db.log_decizie("PROVOCARE_TRECUTA", ",".join(p["grup"]),
                           "martori diferiți: " + ", ".join(f"{t}←{m}" for t, m in potrivire.items()), clock.zi_curenta())
            inchise.append((p["id"], "trecuta"))
        elif acum > p["termen"]:
            pastrat = pastreaza(p["grup"])
            db.inchide_provocare(p["id"], "esuata", {**p["raspunsuri"], "pastrat": pastrat})
            # grupul devine o singură identitate și își recâștigă statutul prin martori (motorul lui Tibi):
            # statutul vechi al telefoanelor din grup nu mai e păstrat (decizia 2 nu se aplică după o provocare picată)
            db.sterge_verificati_din(p["grup"])
            db.log_decizie("PROVOCARE_ESUATA", ",".join(p["grup"]),
                           "nu toate telefoanele au fost atinse de martori diferiți în același minut: un singur corp, "
                           f"rămâne {pastrat}", clock.zi_curenta())
            inchise.append((p["id"], "esuata"))
    return inchise


def pentru_telefon(telefon_id: str, acum: float | None = None) -> dict | None:
    """Ce vede telefonul: provocarea activă în care e implicat și câte secunde mai are."""
    acum = time.time() if acum is None else acum
    for p in db.provocari("activa"):
        if telefon_id in p["grup"]:
            return {"id": p["id"], "secunde": max(0, int(p["termen"] - acum))}
    return None
