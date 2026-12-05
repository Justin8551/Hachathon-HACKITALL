"""Toate pragurile motorului de reguli, într-un singur loc.

Valorile sunt cele din document („Fiecare regulă, gata de scris în cod”) și din deciziile 1–5.
Unele se pot suprascrie din mediu (de exemplu în .env), pentru demo.
"""
import os


def _int(nume, implicit):
    return int(os.environ.get(nume, implicit))


def _bool(nume, implicit):
    return os.environ.get(nume, "1" if implicit else "0") == "1"


# R3 contopirea
MERGE_CO = 0.9              # apar împreună în cel puțin 90% din liste
MERGE_MIN_ORE = 10          # minim 10 ore în liste pentru fiecare telefon
MERGE_MIN_MARTORI = _int("MERGE_MIN_MARTORI", 3)              # decizia 4: dovezi de la cel puțin 3 martori diferiți
MERGE_DOAR_MARTORI_VERIFICATI = _bool("MERGE_DOAR_MARTORI_VERIFICATI", True)  # listele contează doar de la verificați

# R7 complementaritatea
J_COMP = 0.25               # indicele Jaccard al martorilor
CO_COMP = 0.05              # ore comune / min(ore)
COMP_MIN_ORE = 10           # doar telefoane văzute cel puțin 10 ore

# R5 încrederea din rădăcini
TRUST_FRAC = 0.2            # prag = 0,2 × mediana scorurilor rădăcinilor
GREUTATE_MAX = 5            # greutatea unei muchii = min(zile împreună, 5)

# R6 continuitatea
T_CONT = 2                  # mediana orelor pe zi
CONT_FEREASTRA = 7          # ultimele 7 zile

# R8 bugetul de fini (deciziile 1, 3, 5)
BUDGET = 3                  # fini pentru fiecare martor
BUDGET_PERIOD = 30          # pe ultimele 30 de zile
MIN_MARTORI_SPONSOR = _int("MIN_MARTORI_SPONSOR", 3)   # decizia 5: întâlniri cu ≥3 verificați diferiți...
SPONSOR_FEREASTRA = 7                                  # ...în ultimele 7 zile, fără candidat
RADACINI_SCUTITE_SPONSOR = _bool("RADACINI_SCUTITE_SPONSOR", False)  # rădăcinile scapă de regula de mai sus

# Modul demo: fără R5 (SybilRank), R6 (continuitate) și R7 (contopire prin complementaritate), iar rădăcinile sunt scutite de regula
# nouă a sponsorilor (decizia 5), ca oamenii din sală să poată trece în câteva minute. Se pornește cu MOD_DEMO=1 în mediu (.env). Implicit oprit.
MOD_DEMO = _bool("MOD_DEMO", False)

# R9 proba
PROBA = _int("PROBA", 14)

# R10 nașul
NAS_DAYS = 3

# Decizia 2: statusul se pierde după atâtea zile la rând fără continuitate
NOCONT_MAX = 14
