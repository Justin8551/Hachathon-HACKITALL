"""Datele de intrare și de ieșire ale motorului de reguli (contractul 5).

Toate tipurile mici sunt NamedTuple, deci se pot da și ca tupluri simple:
    Intalnire("d_1", "d_2", 3, 14) == ("d_1", "d_2", 3, 14)
"""
from dataclasses import dataclass, field
from typing import NamedTuple


class Telefon(NamedTuple):
    id: str
    buletin: bool


class Intalnire(NamedTuple):
    """O întâlnire semnată de ambele telefoane (R1 e aplicat de server înainte)."""
    a: str
    b: str
    zi: int
    ora: int


class ListaAuz(NamedTuple):
    """Telefoanele auzite de un martor într-o oră (fără martor)."""
    martor: str
    zi: int
    ora: int
    telefoane: tuple


class Sponsorizare(NamedTuple):
    """Un rând din registru: martorul (telefon) a consumat un fin pentru fin (identitate) în ziua zi."""
    martor: str
    fin: str
    zi: int


@dataclass
class Stare:
    telefoane: list                       # list[Telefon]
    intalniri: list                       # list[Intalnire]
    liste_auz: list = field(default_factory=list)          # list[ListaAuz]
    radacini: set = field(default_factory=set)             # id-uri de telefon
    sponsorizari: list = field(default_factory=list)       # list[Sponsorizare], registrul complet
    verificati_din: dict = field(default_factory=dict)     # telefon (identitate) -> ziua verificării
    fara_continuitate_zile: dict = field(default_factory=dict)  # identitate -> zile la rând fără continuitate
    grupuri_provocare_esuata: list = field(default_factory=list)  # list[set[telefon]]
    garantii_nas: set = field(default_factory=set)         # perechi (nas, fin): nașul garantează „de acum”, fără cele 3 zile


@dataclass
class Rezultat:
    status: dict            # identitate (sau telefon contopit) -> "gri" | "partial" | "deplin" | "respins"
    cod: dict               # identitate (sau telefon contopit) -> cod de motiv
    identitate_a: dict      # telefon -> identitate (reprezentantul grupului)
    sponsorizari_noi: list  # list[Sponsorizare], de adăugat în registru
    verificati_noi: dict    # identitate -> zi, de adăugat în verificati_din
    fara_continuitate_zile: dict = field(default_factory=dict)  # contorul nou, de salvat (decizia 2)
