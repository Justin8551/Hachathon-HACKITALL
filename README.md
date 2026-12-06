# Hackathon 2080 · Ești uman? · Cele trei chei

În 2080, un site nu mai poate deosebi un om de un AI după cum scrie sau după cum dă click.
Proiectul nostru nu mai pune CAPTCHA, ci folosește o dovadă din lumea reală: **oamenii își ciocnesc
telefoanele**, iar fiecare întâlnire e semnată de ambele telefoane. Din aceste întâlniri se formează
o rețea de încredere. Un om nou e verificat când l-au întâlnit față în față oameni deja verificați.
Când intră pe un site, telefonul trimite doar **statusul** („om verificat”) și un cod anonim.
Site-ul nu află numele, telefonul sau cine l-a garantat.

Specificația: `docs/00_context_comun.md` și documentul PDF din `docs/`.

**Echipa:** Justin (backend, telefon, admin, prezentare, site demo) · Tibi (motorul de reguli,
simularea, atestarea) · Aylin (pagina de demo, graful, pitch-ul).

## Cum funcționează, pe scurt

1. **Înscrierea.** Fiecare telefon își face o cheie secretă (ECDSA P-256, prin Web Crypto), care nu
   iese niciodată din telefon. Primele telefoane de încredere sunt **rădăcinile**, alese din /admin.
2. **Ciocnirea.** Doi oameni își lovesc ușor telefoanele. Serverul le împerechează după momentul
   exact al loviturii, măsurat de senzori. Dacă nu e clar cine cu cine, cere „mai loviți o dată”.
   Întâlnirea contează doar dacă o semnează **ambele** telefoane.
3. **Regulile** (motorul lui Tibi, recalculat în fundal):
   - un om nou devine verificat când îl confirmă **2 martori verificați**;
   - fără buletin, martorii sunt **nași**: trebuie să-l fi întâlnit în 3 zile diferite sau
     să spună „garantez de acum”;
   - fiecare martor poate garanta pentru cel mult **3 oameni pe lună**;
   - după garanție, omul trece printr-o perioadă de **probă**, apoi devine **deplin**.
   Statusuri posibile: gri → în probă → deplin, sau respins.
4. **Provocarea simultană.** Dacă două telefoane par să fie ale aceluiași om (atinse pe rând de
   aceiași martori), le cerem ca în același minut fiecare să fie confirmat de alt martor.
   Un om nu poate fi în două locuri deodată. Dacă provocarea pică, grupul contează ca o singură identitate.
5. **Delegarea.** Un om verificat își poate trimite un agent AI pe un site, dar agentul e legat de el
   și folosește garanția lui, nu primește una nouă.
6. **Site-ul, în loc de CAPTCHA.** Site-ul afișează un QR, omul acceptă pe telefon, iar site-ul primește
   doar statusul și un pseudonim. Un om primește un singur bilet, oricâte conturi ar avea.

## Pornire

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # apoi schimbă ADMIN_TOKEN
pytest -q
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Verificare: `http://127.0.0.1:8000/health`.

Telefoanele au nevoie de **HTTPS** pentru chei și senzori, așa că expunem serverul printr-un tunel:

```bash
cloudflared tunnel --url http://localhost:8000
```

Pagina /prezentare găsește singură linkul tunelului și îl pune în QR. Dacă vrei alt link, setează `PUBLIC_URL` în `.env`.

> Serverul se oprește cu **Ctrl+C**. Cu Ctrl+Z rămâne suspendat și ține baza de date blocată.

## Pagini

| Adresă | Ce e |
|---|---|
| `/phone` | Aplicația de pe telefon: înscriere, ciocnire, status, naș, provocare, Portofel |
| `/admin` | Rădăcini, resetare, provocări automate pornite/oprite, golirea biletelor de pe site |
| `/prezentare` | Pentru proiector: graful sălii, un QR mare pentru public, evenimente în timp real |
| `/site` | Site demo (Arena 2080) care cere „dovedește că ești om” în loc de CAPTCHA |
| `/demo` | Pagina de demo a echipei (Aylin) |
| `/sim/replay/meta`, `/sim/replay/{zi}` | Datele simulării fermelor de boți, zi cu zi, pentru reluarea din /demo (Tibi) |
| `/atestare`, `/verifica` (POST), `/.well-known/esti-uman.json` | Serviciul de atestare pentru site-uri: emite și verifică dovada, publică cheia (Tibi) |
| `/health` | Starea serverului |

## Setări `.env`

| Variabilă | Ce face |
|---|---|
| `ADMIN_TOKEN` | Parola pentru /admin (nu se pune pe git) |
| `DEMO_ZI_SECUNDE` | Câte secunde reale ține o „zi” în demo (ex. 10) |
| `PROBA`, `PROBA_ZILE` | Cât durează proba, în zile de demo |
| `MOD_DEMO` | Reguli mai blânde pentru o sală mică (ex. sare peste verificarea de grup R5) |
| `RADACINI_SCUTITE_SPONSOR` | Rădăcinile nu consumă din bugetul de garanții |
| `ATESTARE` | Pornește legătura cu serviciul de atestare |
| `PROVOCARE_AUTO` | Provocările pornesc singure |
| `PUBLIC_URL` | Linkul pus în QR (opțional, altfel se ia din tunel) |

Testele își fixează singure setările (`tests/conftest.py`), deci nu depind de `.env`.

## Structură

```
app/
  main.py               pornirea aplicației, leagă paginile tuturor
  intalniri.py          înscriere și întâlniri semnate de ambele telefoane
  ciocnire.py           împerecherea telefoanelor după momentul loviturii
  provocare.py          provocarea simultană
  delegare.py           agenți AI legați de un om
  nas.py                garanția de naș („garantez de acum”)
  verificare.py         „dovedește că ești om” pentru site
  rules_adapter.py      puntea dintre baza de date și motorul de reguli
  rules_provizoriu.py   motor de rezervă, dacă lipsește cel al lui Tibi
  rules/                motorul de reguli (Tibi)
  graf.py, prezentare.py  datele pentru graf și proiector
  routers/              rutele HTTP (phone, admin, demo, sim, atestare)
  static/               paginile HTML/JS
tests/                  testele (pytest)
docs/                   specificația
```

## Branch-uri

`justin/backend` · `tibi/reguli` · `aylin/demo`. În `main` intră doar ce trece de `pytest -q`.
Nu se urcă pe git: `.env`, `.venv/`, `*.db`, chei.