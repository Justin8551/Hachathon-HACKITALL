"""Ceasul demo-ului: o „zi” durează DEMO_ZI_SECUNDE secunde.

Ziua 0 începe la START (salvat în baza de date la prima pornire).
Orele dintr-o zi merg de la 7 la 23, ca în simulare.
Parametrul `acum` există ca testele să poată controla timpul.
"""
import time

from app import config, db

PRIMA_ORA, NR_ORE = 7, 17   # orele 7..23


def _start() -> float:
    v = db.get_meta("start_ceas")
    if v is None:
        v = str(time.time())
        db.set_meta("start_ceas", v)
    return float(v)


def reseteaza_ceasul(acum: float | None = None) -> None:
    db.set_meta("start_ceas", str(time.time() if acum is None else acum))


def secunde_scurse(acum: float | None = None) -> float:
    acum = time.time() if acum is None else acum
    return max(0.0, acum - _start())


def zi_curenta(acum: float | None = None) -> int:
    return int(secunde_scurse(acum) // config.demo_zi_secunde())


def ora_curenta(acum: float | None = None) -> int:
    z = config.demo_zi_secunde()
    in_zi = secunde_scurse(acum) % z
    return PRIMA_ORA + int(in_zi * NR_ORE // z)
