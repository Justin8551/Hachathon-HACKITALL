"""Serviciul de atestare, fără FastAPI: logica pe care routerul (app/routers/atestare.py) o apelează.

Backend-ul îi dă două funcții proprii, ca serviciul să nu știe nimic despre baza de date sau despre cum sunt păstrate cheile
telefoanelor:
  status_pentru_telefon(pk)  -> (status, identitate) sau None dacă telefonul nu există
                                (status = gri | partial | deplin | respins, ca în motor)
  verifica_semnatura_telefon(pk, mesaj_bytes, semnatura_b64u) -> bool

Telefonul semnează mesajul canonic {"nonce", "pk", "site", "ts"} (chei sortate, ca în rest), cu aceeași cheie P-256
cu care semnează întâlnirile. `ts` e în secunde și trebuie să fie în ±60 s față de ceasul serverului.
Fiecare metodă întoarce (cod_http, corp_json).
"""
import time

from app.rules import atestare as A

TOLERANTA_TS = 60


class ServiciuAtestare:
    def __init__(self, cheie, secret, status_pentru_telefon, verifica_semnatura_telefon, ceas=time.time):
        self.cheie = cheie
        self.secret = secret
        self.status_pentru_telefon = status_pentru_telefon
        self.verifica_semnatura_telefon = verifica_semnatura_telefon
        self.ceas = ceas

    def chei(self):
        """GET /.well-known/esti-uman.json"""
        return 200, {"keys": [A.jwk_public(self.cheie)]}

    def cere(self, corp):
        """POST /atestare: {pk, site, nonce, ts, semnatura}"""
        if not isinstance(corp, dict):
            return 400, {"eroare": "FORMAT"}
        pk, site, nonce, ts, semn = (corp.get(k) for k in ("pk", "site", "nonce", "ts", "semnatura"))
        if not all(isinstance(x, str) and x for x in (pk, site, nonce, semn)) or isinstance(ts, bool) \
                or not isinstance(ts, int):
            return 400, {"eroare": "FORMAT"}
        if len(nonce) > A.NONCE_MAX or not A.normalizeaza_site(site):
            return 400, {"eroare": "FORMAT"}
        acum = int(self.ceas())
        if abs(acum - ts) > TOLERANTA_TS:
            return 400, {"eroare": "TS_INVALID"}
        mesaj = A.canonic({"nonce": nonce, "pk": pk, "site": site, "ts": ts})
        try:
            semnatura_buna = bool(self.verifica_semnatura_telefon(pk, mesaj, semn))
        except Exception:
            semnatura_buna = False
        if not semnatura_buna:
            return 401, {"eroare": "SEMNATURA_TELEFON"}
        gasit = self.status_pentru_telefon(pk)
        if gasit is None:
            return 404, {"eroare": "TELEFON_NECUNOSCUT"}
        status, identitate = gasit
        return 200, {"atestare": A.emite(self.cheie, status, identitate, site, nonce, self.secret, acum)}

    def verifica(self, corp):
        """POST /verifica: {atestare, site, nonce, status_minim?}; pentru site-urile care nu verifică singure semnătura."""
        if not isinstance(corp, dict):
            return 400, {"eroare": "FORMAT"}
        site, nonce = corp.get("site"), corp.get("nonce")
        minim = corp.get("status_minim", "deplin")
        if not isinstance(site, str) or not isinstance(nonce, str) or minim not in A.STATUSURI:
            return 400, {"eroare": "FORMAT"}
        j = A.jwk_public(self.cheie)
        ok, motiv, mesaj = A.verifica(corp.get("atestare"), {j["kid"]: j}, site, nonce, int(self.ceas()), minim)
        return 200, {"valid": ok, "motiv": motiv, "status": mesaj["status"] if mesaj else None}


def incarca_sau_creeaza_cheie(cale):
    """Citește cheia serverului din `cale` (PEM); dacă fișierul lipsește, creează una nouă și o salvează acolo."""
    import os
    if os.path.exists(cale):
        with open(cale, "rb") as f:
            return A.cheie_din_pem(f.read())
    cheie = A.genereaza_cheie()
    folder = os.path.dirname(cale)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(cale, "wb") as f:
        f.write(A.cheie_in_pem(cheie))
    try:
        os.chmod(cale, 0o600)
    except OSError:
        pass
    return cheie


def din_mediu(status_pentru_telefon, verifica_semnatura_telefon, mediu=None):
    """Construiește serviciul din variabilele de mediu:
         ATESTARE_KEY_PATH  implicit keys/atestare.pem (se creează dacă lipsește)
         ATESTARE_SECRET    secretul pseudonimelor; dacă lipsește, se păstrează în fișierul de lângă cheie (.secret)
    """
    import os
    import secrets
    mediu = os.environ if mediu is None else mediu
    cale = mediu.get("ATESTARE_KEY_PATH", "keys/atestare.pem")
    cheie = incarca_sau_creeaza_cheie(cale)
    secret = mediu.get("ATESTARE_SECRET")
    if secret:
        secret = secret.encode("utf-8")
    else:
        cale_secret = cale + ".secret"
        if os.path.exists(cale_secret):
            with open(cale_secret, "rb") as f:
                secret = f.read()
        else:
            secret = secrets.token_hex(32).encode("ascii")
            with open(cale_secret, "wb") as f:
                f.write(secret)
            try:
                os.chmod(cale_secret, 0o600)
            except OSError:
                pass
    return ServiciuAtestare(cheie, secret, status_pentru_telefon, verifica_semnatura_telefon)
