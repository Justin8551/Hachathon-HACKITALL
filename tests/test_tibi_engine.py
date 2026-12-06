"""Testele motorului de reguli, cu exemplele numerice din document."""
import pytest

from app.rules import constante as C
from app.rules import engine
from app.rules.engine import evaluate, continuitate, contopiri_liste, jaccard, alege_sponsori
from app.rules.model import Stare, Telefon, Intalnire, ListaAuz, Sponsorizare

RADACINI = ["Ion", "R2", "R3", "R4"]


def zilnic(a, b, zile, ore=(9, 10, 11)):
    return [Intalnire(a, b, z, h) for z in zile for h in ore]


def sat(zile=range(7), extra=()):
    """Un sat mic: 4 rădăcini care se întâlnesc zilnic, Maria (întâlnește Ion, R2, R3) și Ana (Ion, Maria)."""
    m = []
    for i, a in enumerate(RADACINI):
        for b in RADACINI[i + 1:]:
            m += zilnic(a, b, zile)
    for b in ("Ion", "R2", "R3"):
        m += zilnic("Maria", b, zile)
    m += zilnic("Ana", "Ion", zile) + zilnic("Ana", "Maria", zile)
    return m + list(extra)


def tel(*ids, fara_buletin=()):
    return [Telefon(t, t not in fara_buletin) for t in ids]


# ------------------------------------------------------------------ R6

def test_R6_mediana_exemplu():
    ore = {z: set(range(n)) for z, n in enumerate([3, 0, 2, 5, 1, 4, 2])}
    assert continuitate(ore, 6)                       # sortat [0,1,2,2,3,4,5] -> mediana 2


def test_R6_prag_1_5_identic_cu_2(monkeypatch):
    for zile in ([3, 0, 2, 5, 1, 4, 2], [1, 1, 1, 2, 2, 2, 0], [2, 2, 2, 1, 1, 1, 1]):
        ore = {z: set(range(n)) for z, n in enumerate(zile)}
        monkeypatch.setattr(C, "T_CONT", 2)
        a = continuitate(ore, 6)
        monkeypatch.setattr(C, "T_CONT", 1.5)
        assert continuitate(ore, 6) == a


def test_R6_cine_intra_tarziu_are_nevoie_de_4_zile():
    ore = {10: {1, 2}, 11: {1, 2}, 12: {1, 2}}
    assert not continuitate(ore, 12)                  # 3 zile din 7
    ore[13] = {1, 2}
    assert continuitate(ore, 13)                      # 4 zile din 7


# ------------------------------------------------------------------ R3

def _liste_T1_T2(martori):
    """T1 apare în liste 40 de ore, T2 în 38, iar 37 împreună (exemplul din document)."""
    liste, intal = [], []
    ore = [(z, h) for z in range(5) for h in range(8, 18)][:41]
    for k, (z, h) in enumerate(ore):
        M = martori[k % len(martori)]
        if k < 37:
            aud = ["T1", "T2"]                              # 37 de ore împreună
        elif k == 37:
            aud = ["T2"]                                    # T2: 37 + 1 = 38 de ore
        else:
            aud = ["T1"]                                    # T1: 37 + 3 = 40 de ore
        liste.append(ListaAuz(M, z, h, tuple(aud)))
        intal += [Intalnire(M, t, z, h) for t in aud]
    return liste, intal


def test_R3_T1_T2_contopite_cu_3_martori():
    liste, intal = _liste_T1_T2(["M1", "M2", "M3"])
    idx = {}
    for m in intal:
        idx.setdefault((m.zi, m.ora), set()).add(frozenset((m.a, m.b)))
    perechi = contopiri_liste(liste, idx, None)
    assert ("T1", "T2") in perechi


def test_R3_un_singur_martor_nu_ajunge():
    liste, intal = _liste_T1_T2(["M1"])
    idx = {}
    for m in intal:
        idx.setdefault((m.zi, m.ora), set()).add(frozenset((m.a, m.b)))
    assert contopiri_liste(liste, idx, None) == []        # decizia 4: cel puțin 3 martori diferiți


def test_R3_formularea_B_lista_fara_intalnire_semnata_nu_conteaza():
    liste, intal = _liste_T1_T2(["M1", "M2", "M3"])
    intal = [m for m in intal if m.b != "T2"]               # martorii nu au întâlniri semnate cu T2
    idx = {}
    for m in intal:
        idx.setdefault((m.zi, m.ora), set()).add(frozenset((m.a, m.b)))
    assert contopiri_liste(liste, idx, None) == []


def test_R3_exemplu_procente():
    assert 37 / 38 >= C.MERGE_CO


# ------------------------------------------------------------------ R7

def test_R7_jaccard_exemplu():
    assert jaccard({"A", "B", "C", "D"}, {"B", "C", "D", "E"}) == pytest.approx(0.6)


def test_R7_telefoane_pe_rand_sunt_acelasi_corp():
    m = []
    for z in range(7):
        for h in range(8, 20):
            t = "P1" if h % 2 else "P2"                       # pornite pe rând, niciodată în aceeași oră
            for w in ("A", "B", "C"):
                m.append(Intalnire(t, w, z, h))
    stare = Stare(telefoane=tel("P1", "P2", "A", "B", "C"), intalniri=m)
    rez = evaluate(stare, 6)
    assert rez.identitate_a["P2"] == "P1"
    assert rez.cod["P2"] == "CONTOPIT_CU:P1" and rez.status["P2"] == "respins"


# ------------------------------------------------------------------ R8

def test_R8_alegerea_sponsorilor_exemplu():
    buget = {"Ion": 1, "Maria": 3, "Dan": 0}
    assert alege_sponsori({"Ion", "Maria", "Dan"}, buget.get) == ["Maria", "Ion"]


def test_R8_buget_epuizat_in_ultimele_30_de_zile():
    reg = [Sponsorizare("Ion", f"x{k}", 1) for k in range(3)]
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana"), intalniri=sat(),
                  radacini=set(RADACINI), sponsorizari=reg)
    rez = evaluate(stare, 6)
    assert all(s.martor != "Ion" for s in rez.sponsorizari_noi)


def test_R8_sponsorizarile_mai_vechi_de_30_de_zile_nu_mai_conteaza():
    zile = range(40, 47)
    reg = [Sponsorizare("Ion", f"x{k}", 1) for k in range(3)]
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana"), intalniri=sat(zile),
                  radacini=set(RADACINI), sponsorizari=reg)
    rez = evaluate(stare, 46)
    assert any(s.martor == "Ion" for s in rez.sponsorizari_noi)


# ------------------------------------------------------------------ R4, R9

def test_R4_Ana_dupa_Maria():
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana"), intalniri=sat(),
                  radacini=set(RADACINI))
    rez = evaluate(stare, 6)
    assert rez.status["Maria"] == "partial" and rez.status["Ana"] == "partial"
    assert rez.cod["Ana"] == "VERIFICAT_PARTIAL_PROBA"
    assert {s.fin for s in rez.sponsorizari_noi} == {"Maria", "Ana"}
    assert any(s.martor == "Maria" and s.fin == "Ana" for s in rez.sponsorizari_noi)
    assert rez.status["Ion"] == "deplin" and rez.cod["Ion"] == "VERIFICAT_RADACINA"


def test_R9_ziua_8_da_deplin_la_sfarsitul_zilei_21():
    # Ana are prima întâlnire în ziua 8 (indexul 7)
    m = [x for x in sat(range(0, 21)) if not ("Ana" in (x.a, x.b) and x.zi < 7)]
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana"), intalniri=m, radacini=set(RADACINI))
    r19 = evaluate(stare, 19)
    r20 = evaluate(stare, 20)
    assert r19.status["Ana"] == "partial"
    assert r20.status["Ana"] == "deplin" and r20.cod["Ana"] == "VERIFICAT_DEPLIN"


# ------------------------------------------------------------------ R10

def test_R10_Radu_un_singur_nas():
    extra = zilnic("Radu", "Ion", [0, 1, 3]) + zilnic("Radu", "Maria", [0, 4])
    extra += zilnic("Radu", "Z", range(7)) + zilnic("Z", "Q", range(7))
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana", "Radu", "Z", "Q", fara_buletin=("Radu",)),
                  intalniri=sat(extra=extra), radacini=set(RADACINI))
    rez = evaluate(stare, 6)
    assert rez.cod["Radu"] == "ASTEAPTA_NASI"
    extra2 = extra + zilnic("Radu", "Maria", [5])               # Maria îl mai întâlnește o zi
    stare.intalniri = sat(extra=extra2)
    rez = evaluate(stare, 6)
    assert rez.status["Radu"] == "partial"


def _radu_cu_un_nas():
    extra = zilnic("Radu", "Ion", [0, 1, 3]) + zilnic("Radu", "Maria", [0, 4])      # Maria: doar 2 zile
    extra += zilnic("Radu", "Z", range(7)) + zilnic("Z", "Q", range(7))
    return Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana", "Radu", "Z", "Q", fara_buletin=("Radu",)),
                 intalniri=sat(extra=extra), radacini=set(RADACINI))


def test_R10_garantia_de_nas_tine_loc_de_cele_3_zile():
    stare = _radu_cu_un_nas()
    assert evaluate(stare, 6).cod["Radu"] == "ASTEAPTA_NASI"
    stare.garantii_nas = {("Maria", "Radu")}
    rez = evaluate(stare, 6)
    assert rez.status["Radu"] == "partial"


def test_R10_garantia_e_pe_directie_nas_fin():
    stare = _radu_cu_un_nas()
    stare.garantii_nas = {("Radu", "Maria")}                    # invers: nu îl ajută pe Radu
    assert evaluate(stare, 6).cod["Radu"] == "ASTEAPTA_NASI"


def test_R10_garantia_fara_nicio_intalnire_nu_face_nas():
    stare = _radu_cu_un_nas()
    stare.garantii_nas = {("R2", "Radu")}                       # R2 și Radu nu s-au întâlnit niciodată
    assert evaluate(stare, 6).cod["Radu"] == "ASTEAPTA_NASI"


def test_R10_garantia_nu_scuteste_cei_doi_nasi():
    extra = zilnic("Radu", "Ion", [6]) + zilnic("Radu", "Maria", [6])          # 2 martori, dar Ion doar o zi
    extra += zilnic("Radu", "Z", range(7)) + zilnic("Z", "Q", range(7))
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana", "Radu", "Z", "Q", fara_buletin=("Radu",)),
                  intalniri=sat(extra=extra), radacini=set(RADACINI))
    stare.garantii_nas = {("Maria", "Radu")}                    # un singur naș, chiar garantat
    assert evaluate(stare, 6).cod["Radu"] == "ASTEAPTA_NASI"


def test_R10_garantii_necunoscute_sau_goale_nu_strica_nimic():
    stare = _radu_cu_un_nas()
    stare.garantii_nas = {("Nimeni", "Radu"), ("Maria", "Nimeni")}
    assert evaluate(stare, 6).cod["Radu"] == "ASTEAPTA_NASI"


def test_R10_doi_nasi_garantati_fara_zile_ajung():
    extra = zilnic("Radu", "Ion", [6]) + zilnic("Radu", "Maria", [6])          # o singură zi cu fiecare
    extra += zilnic("Radu", "Z", range(7)) + zilnic("Z", "Q", range(7))
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana", "Radu", "Z", "Q", fara_buletin=("Radu",)),
                  intalniri=sat(extra=extra), radacini=set(RADACINI))
    assert evaluate(stare, 6).cod["Radu"] == "ASTEAPTA_NASI"
    stare.garantii_nas = {("Ion", "Radu"), ("Maria", "Radu")}
    assert evaluate(stare, 6).status["Radu"] == "partial"


# ------------------------------------------------------------ decizia 5

def _martor_izolat():
    """W e verificat, dar în ultimele 7 zile întâlnește doar telefoanele cărăușului (X, Y)."""
    extra = zilnic("W", "X", range(7)) + zilnic("W", "Y", range(7)) + zilnic("X", "Y", range(7))
    extra += zilnic("X", "Ion", range(7))
    return Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana", "W", "X", "Y"),
                 intalniri=sat(extra=extra), radacini=set(RADACINI), verificati_din={"W": 0})


def test_decizia5_martor_platit_izolat_nu_poate_sponsoriza():
    rez = evaluate(_martor_izolat(), 6)
    assert rez.status["X"] == "gri"
    assert all(s.martor != "W" for s in rez.sponsorizari_noi)


def test_decizia5_fara_regula_noua_martorul_izolat_trece(monkeypatch):
    monkeypatch.setattr(C, "MIN_MARTORI_SPONSOR", 0)
    rez = evaluate(_martor_izolat(), 6)
    assert rez.status["X"] == "partial"
    assert any(s.martor == "W" for s in rez.sponsorizari_noi)


def test_decizia5_trei_radacini_in_sala(monkeypatch):
    """Demo: noi trei suntem rădăcinile. Fiecare cunoaște doar 2 alți verificați, deci fără scutire nu poate sponsoriza."""
    rad = ["Justin", "Tibi", "Aylin"]
    m = []
    for i, a in enumerate(rad):
        for b in rad[i + 1:]:
            m += zilnic(a, b, range(7))
    m += zilnic("Jurat", "Justin", range(7)) + zilnic("Jurat", "Tibi", range(7))
    stare = Stare(telefoane=tel(*rad, "Jurat"), intalniri=m, radacini=set(rad))
    assert evaluate(stare, 6).status["Jurat"] == "gri"
    monkeypatch.setattr(C, "RADACINI_SCUTITE_SPONSOR", True)
    assert evaluate(stare, 6).status["Jurat"] == "partial"


# ------------------------------------------------------------ decizia 2, provocarea, boți

def test_decizia2_statusul_ramane_fara_intalniri():
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana", "Vechi"), intalniri=sat(),
                  radacini=set(RADACINI), verificati_din={"Vechi": 0}, fara_continuitate_zile={"Vechi": 5})
    rez = evaluate(stare, 6)
    assert rez.status["Vechi"] == "partial"
    assert rez.fara_continuitate_zile["Vechi"] == 6


def test_decizia2_statusul_se_pierde_dupa_14_zile_fara_continuitate():
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana", "Vechi"), intalniri=sat(),
                  radacini=set(RADACINI), verificati_din={"Vechi": 0}, fara_continuitate_zile={"Vechi": 13})
    assert evaluate(stare, 6).status["Vechi"] == "gri"


def test_provocare_esuata_un_singur_cont_nu_respins():
    """Grupul devine o identitate; omul nu rămâne fără cont: reprezentantul își câștigă statutul din nou."""
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana"), intalniri=sat(),
                  radacini=set(RADACINI), grupuri_provocare_esuata=[{"Ana", "Maria"}])
    rez = evaluate(stare, 6)
    assert rez.identitate_a["Maria"] == rez.identitate_a["Ana"] == "Ana"      # egalitate: id-ul mai mic
    assert rez.status["Ana"] == "partial"                                      # cont folosibil
    assert rez.status["Maria"] == "respins" and rez.cod["Maria"] == "CONTOPIT_CU:Ana"


def test_provocare_esuata_pastreaza_telefonul_cu_cea_mai_multa_incredere():
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana", fara_buletin=("Ana",)), intalniri=sat(),
                  radacini=set(RADACINI), grupuri_provocare_esuata=[{"Ana", "Maria"}])
    assert evaluate(stare, 6).identitate_a["Ana"] == "Maria"                   # Maria are buletin
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana"), intalniri=sat(),
                  radacini=set(RADACINI), verificati_din={"Maria": 3}, grupuri_provocare_esuata=[{"Ana", "Maria"}])
    rez = evaluate(stare, 6)
    assert rez.identitate_a["Ana"] == "Maria"                                  # Maria avea deja statut
    assert rez.status["Maria"] == "partial"


def test_provocare_esuata_fara_martori_ramane_gri_cu_cod():
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "X", "Y"), intalniri=sat(extra=zilnic("X", "Y", range(7))),
                  radacini=set(RADACINI), grupuri_provocare_esuata=[{"X", "Y"}])
    rez = evaluate(stare, 6)
    assert rez.status["X"] == "gri" and rez.cod["X"] == "PROVOCARE_ESUATA"


def test_botii_care_se_intalnesc_intre_ei_raman_o_insula():
    boti = [f"b{k}" for k in range(20)]
    extra = []
    for i, a in enumerate(boti):
        for b in boti[i + 1:i + 4]:
            extra += zilnic(a, b, range(7), ore=range(8, 20))
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana", *boti), intalniri=sat(extra=extra),
                  radacini=set(RADACINI))
    rez = evaluate(stare, 6)
    assert all(rez.status[rez.identitate_a[b]] in ("gri", "respins") for b in boti)
    assert rez.cod[rez.identitate_a["b0"]] in ("FARA_INCREDERE_RADACINI", "CONTOPIT_CU:b0")


def test_functie_pura_nu_modifica_starea():
    stare = Stare(telefoane=tel("Ion", "R2", "R3", "R4", "Maria", "Ana"), intalniri=sat(), radacini=set(RADACINI))
    inainte = (list(stare.intalniri), list(stare.sponsorizari), dict(stare.verificati_din))
    a = evaluate(stare, 6)
    b = evaluate(stare, 6)
    assert (list(stare.intalniri), list(stare.sponsorizari), dict(stare.verificati_din)) == inainte
    assert a.status == b.status and a.sponsorizari_noi == b.sponsorizari_noi


# ------------------------------------------------------------ MOD_DEMO

def _sala():
    rad = ["Justin", "Tibi", "Aylin"]
    m = []
    for i, a in enumerate(rad):
        for b in rad[i + 1:]:
            m += zilnic(a, b, range(7))
    # juratul s-a întâlnit cu doi dintre noi doar azi (ziua 6), o oră
    m += [Intalnire("Jurat", "Justin", 6, 10), Intalnire("Jurat", "Tibi", 6, 10)]
    return Stare(telefoane=tel(*rad, "Jurat"), intalniri=m, radacini=set(rad))


def test_mod_demo_oprit_juratul_nou_nu_trece_de_continuitate():
    rez = evaluate(_sala(), 6)
    assert rez.status["Jurat"] == "gri" and rez.cod["Jurat"] == "SUB_CONTINUITATE"


def test_mod_demo_pornit_juratul_nou_e_verificat_dupa_prima_intalnire(monkeypatch):
    monkeypatch.setattr(C, "MOD_DEMO", True)
    rez = evaluate(_sala(), 6)
    assert rez.status["Jurat"] == "partial" and rez.cod["Jurat"] == "VERIFICAT_PARTIAL_PROBA"
    assert rez.status["Justin"] == "deplin"          # rădăcinile rămân rădăcini


def test_mod_demo_nu_schimba_atacul_cu_boti_pe_rand(monkeypatch):
    """Fără R6/R7, un singur om cu 3 telefoane tot nu intră: telefoanele lui nu au 2 martori verificați."""
    monkeypatch.setattr(C, "MOD_DEMO", True)
    st = _sala()
    st.telefoane += tel("Bot1")
    rez = evaluate(st, 6)
    assert rez.status["Bot1"] == "gri"


def _sala_cu_gabriel():
    """3 rădăcini în sală; Gabriel (cu buletin) are întâlniri semnate doar cu doi dintre ei."""
    st = _sala()
    st.telefoane += tel("Gabriel")
    st.intalniri += zilnic("Gabriel", "Tibi", [6]) + zilnic("Gabriel", "Aylin", [6])
    return st


def test_mod_demo_sare_si_R5_cu_putine_telefoane(monkeypatch):
    monkeypatch.setattr(C, "MOD_DEMO", True)
    rez = evaluate(_sala_cu_gabriel(), 6)
    assert rez.status["Gabriel"] == "partial"
    assert rez.cod["Gabriel"] != "FARA_INCREDERE_RADACINI"


def test_mod_demo_pastreaza_martorii_si_provocarea(monkeypatch):
    """R5 sare, dar un telefon fără doi martori verificați tot rămâne gri."""
    monkeypatch.setattr(C, "MOD_DEMO", True)
    st = _sala()
    st.telefoane += tel("Singuratic")
    st.intalniri += zilnic("Singuratic", "Tibi", [6])           # un singur martor
    rez = evaluate(st, 6)
    assert rez.status["Singuratic"] == "gri" and rez.cod["Singuratic"] == "ASTEAPTA_MARTORI"
