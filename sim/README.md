# Simularea „Cele trei chei” (arhiva v6, codul de simulare v5 neschimbat)

Toate cifrele din documentul echipei vin din `final.py`. Fișierele de rezultate se scriu lângă script.
Necesită Python 3 cu `numpy` și `scipy`. Seed-urile sunt fixe: aceeași comandă dă aceleași cifre.

## Comenzile, și fișierul pe care îl produce fiecare

| Comandă | Fișier | Durată aprox. |
|---|---|---|
| `DAYS=21 PROBA=14 python3 final.py` | `rezultate_21_zile_proba14.csv` + `rulare_21_zile_201.csv` — **rezultatele principale** (sistemul propus) | 15–20 min |
| `python3 final.py` | `rezultate_finale.csv` (aici redenumit `rezultate_14_zile_proba7.csv`) + `fereastra_primele_zile_201.csv` | 15 min |
| `DAYS=60 python3 final.py 201` | `rezultate_60_zile_201.csv` + `rulare_60_zile_201.csv` — bugetul reînnoit la 30 de zile | 8 min |
| `ABL=doar_buletin DAYS=21 PROBA=14 python3 final.py 201` | `abl_doar_buletin.csv` (la fel: `fara_contopire`, `fara_martori`) | 3 min |
| `./ruleaza_sensibilitate.sh` | `rezultate_21_zile_proba14_tcont1.0_merge0.9.csv` (continuitate 1 oră, 9 orașe) + `rezultate_21_zile_proba14_201_tcont*_merge*.csv` (orașul 201) — sensibilitatea la praguri (`final_sens.py` = `final.py` + `T_CONT`, `MERGE_CO` din mediu) | 25 min |
| `DAYS=21 PROBA=14 python3 final_orb.py` | `rezultate_21_zile_proba14.csv` (aici redenumit `test_orb_v5_rezultate.csv`) — **testul orb real**: regulile v5 înghețate, 9 orașe noi (seed 301–332); `final_orb.py` = `final.py` cu altă listă de orașe | 15–20 min |
| `NOCARD=1 DAYS=21 PROBA=14 python3 final_v5_teste_extra.py 201` | testul fără buletin: cărăușii (K) n-au buletin; în orașul 201, 20 de identități din 20 de corpuri, 8 cu telefoanele pornite pe rând | 4 min |
| `NPAID=10 NPH=50 DAYS=21 PROBA=14 python3 final_v5_teste_extra.py 201` | 10 martori plătiți și 50 de telefoane; în orașul 201, 5 identități | 4 min |
| `DAYS=21 PROBA=14 python3 final_registru.py` | `registru_21_zile_proba14.csv` — **bugetul ținut într-un registru cronologic**, ca pe server: evaluare zilnică, finul nu se returnează, buget pe ultimele 30 de zile, status păstrat, trei ordini (sosire, aleator, atacatorii primii) | 15 min |
| `python3 test_orb.py` | afișează prima rulare a testului orb (100 de identități din 20 de corpuri) | 1 min |

Rularea principală se poate împărți pe două procese (de exemplu `... final.py 201 202 203 211` și `... final.py 212 221 222 231 232`); fișierele rezultate se pun apoi unul sub altul.

## Ce e nou în v5 (după feedbackul din 5 decembrie)

- **Bugetul de fini se aplică tuturor identităților noi.** În v4, 5 martori plătiți îl ocoleau (50 de identități din 6 corpuri).
- **Bugetul se reînnoiește la 30 de zile** (contează la `DAYS=60`).
- **Perioada de probă e o regulă în cod** (`PROBA`, implicit 7 zile). Rezultatele arată că 7 zile nu ajung, deci sistemul propus folosește 14.
- **Atac U**: 200 de boți raportează singuri întâlniri cu oameni reali (testează semnătura dublă).
- **Atac L**: 20 de cărăuși cu 100 de telefoane care intră abia în ziua 8.
- **Naș**: 15% dintre oamenii cinstiți nu au buletin cu cip; intră dacă doi oameni verificați i-au întâlnit în cel puțin 3 zile diferite.
- **Complicii (D)** folosesc câte 2 complici pe bot; boții fără corp își inventează întâlniri în fiecare oră.

## Variante în fișiere

`reguli` · `reguli+buget_fini` · `reguli+buget_fini+proba` (= sistemul propus).
„Corpuri folosite” = oameni reali folosiți de atacator care nu au deja identitate. Garanția: identități obținute ≤ corpuri folosite;
coloana `identitati_peste_corpuri` arată cât o depășește fiecare variantă.

## Ce știm după feedbackul de seară

- **Buletinul nu e obligatoriu în model:** prin naș, 20 de cărăuși fără buletin obțin tot 20 de identități (test `NOCARD=1` al colegului, în `final_v5_teste_extra.py`). Cheile obligatorii sunt corpul și martorii; buletinul e calea rapidă și ancora de răspundere.
- **Atacul U (semnătura unilaterală) e adevărat prin construcție:** boții fără corp nu pot apărea lângă un om. E o regulă aplicată, nu un rezultat.
- **Reînnoirea bugetului e aproximată** (salt în ziua 31), iar statusul „verificat” se poate pierde și recâștiga între evaluări.
- **Testul orb real ține:** pe 9 orașe noi, cel mult 4 identități peste corpuri, oameni verificați 96,4–99,9%; un coleg a obținut aceleași cifre independent.
- **Bugetul reînnoit:** 5 identități în plus după 60 de zile, nu 5 pe lună; în model, bugetul necheltuit se adună. Plafonul calculat: k martori plătiți pot sprijini cel mult 3k/2 identități noi la 30 de zile.
- **Sensibilitate:** contopirea (85–95%) nu schimbă nimic. Continuitatea e sensibilă în ambele direcții: cu 1 oră pe zi (toate cele 9 orașe), oamenii verificați urcă la 99,3–100% și izolații la 94,7–100%, dar hoțul care schimbă 30 de telefoane la fiecare oră câștigă identități în 8 orașe din 9 (cel mult +7, în 221), iar maximul pe oraș urcă de la 4 la 8 identități peste corpuri; cu 2,5 ore (orașul 201), 0 în plus, dar izolații verificați scad de la 95,4% la 60%. Pragul de 1,5 ore nu e un test separat: mediana a 7 numere întregi e un număr întreg, deci se comportă ca 2 ore.

## Limitele modelului

Un singur tip de oraș (2.000 de oameni, 50 de rădăcini, 15 locuri de muncă, 50 de localuri); toate atacurile rulează simultan, în același oraș,
și se pot influența; pragurile (`T_CONT=2`, `MERGE_CO=0.9`, `J_COMP=0.25`, `BUDGET=3`, `PROBA`) sunt alese de echipă; semnătura dublă e testată
ca logică, nu ca criptografie; ablația `fara_martori` scoate rețeaua de încredere (rădăcini și doi martori), dar păstrează continuitatea, care
se bazează tot pe martori. Orașul, rutinele, regulile și atacurile sunt scrise de echipă.

## Ce e nou în arhiva v6

- `ruleaza_sensibilitate.sh` testează 1 oră în loc de 1,5 (vezi nota din script) și conține comenzile pentru cele 9 orașe.
- Nou: `rezultate_21_zile_proba14_tcont1.0_merge0.9.csv` (9 orașe). Scos: fișierul cu 1,5 ore, identic cu cel de 2 ore.
- Codul de simulare (`final.py`, `final_sens.py`, `final_orb.py`) e neschimbat față de v5.
- `final_v5_teste_extra.py` al colegului: `final.py` + variabilele `NOCARD`, `NPAID`, `NPH` (cu valorile implicite dă exact cifrele din `final.py`). Reconstruit dintr-un text lipit, cu `__file__` și `__name__` refăcute.
- `final_registru.py`: `final.py` cu bugetul ținut într-un registru cronologic. Rezultat, sistemul propus: martorii plătiți obțin 1–3 identități (față de 0–4 în model), cel mult 3 peste corpuri pe oraș, în toate cele trei ordini. Condiție: serverul alege automat sponsorii, martorii nu pot refuza.
- Continuitatea de 1 oră a fost reprodusă de un coleg pe alt calculator: fișier identic.
