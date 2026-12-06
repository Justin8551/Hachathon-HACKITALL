"""Baza de date SQLite. Schema e cea din 01_pasi_Justin.md, Pasul 1.

Toate funcțiile deschid o conexiune nouă (simplu și sigur cu FastAPI).
Calea vine din DB_PATH, deci testele pot folosi o bază temporară.
"""
import json
import sqlite3
from datetime import datetime

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(
    cheie TEXT PRIMARY KEY,
    valoare TEXT
);
CREATE TABLE IF NOT EXISTS telefoane(
    id TEXT PRIMARY KEY,
    pubkey_jwk TEXT NOT NULL,
    label TEXT,
    buletin INTEGER NOT NULL DEFAULT 0,
    creat_zi INTEGER NOT NULL,
    radacina INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sesiuni(
    session_id TEXT PRIMARY KEY,
    a TEXT NOT NULL,
    nonce TEXT NOT NULL UNIQUE,
    ts REAL NOT NULL,
    b TEXT,
    ts_mesaj TEXT,
    sig_b TEXT,
    stare TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS intalniri(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    a TEXT NOT NULL,
    b TEXT NOT NULL,
    zi INTEGER NOT NULL,
    ora INTEGER NOT NULL,
    session_id TEXT UNIQUE,
    sig_a TEXT,
    sig_b TEXT,
    nonce TEXT
);
CREATE TABLE IF NOT EXISTS liste_auz(
    martor TEXT NOT NULL,
    zi INTEGER NOT NULL,
    ora INTEGER NOT NULL,
    telefoane_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sponsorizari(
    martor TEXT NOT NULL,
    fin TEXT NOT NULL,
    zi INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS verificati(
    identitate TEXT PRIMARY KEY,
    din_zi INTEGER NOT NULL,
    nivel TEXT NOT NULL,
    fara_continuitate INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS decizii(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    zi INTEGER NOT NULL,
    cod TEXT NOT NULL,
    subiect TEXT,
    detalii TEXT
);
CREATE TABLE IF NOT EXISTS provocari(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cod TEXT NOT NULL,
    termen REAL NOT NULL,
    grup_json TEXT NOT NULL,
    raspunsuri_json TEXT NOT NULL DEFAULT '{}',
    stare TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS intalniri_respinse(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    a TEXT,
    b TEXT,
    zi INTEGER NOT NULL,
    motiv TEXT
);
CREATE TABLE IF NOT EXISTS garantii_nas(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nas TEXT NOT NULL,
    fin TEXT NOT NULL,
    stare TEXT NOT NULL,          -- cerut | garantat | amanat
    zi INTEGER NOT NULL,
    sig TEXT
);
CREATE TABLE IF NOT EXISTS delegari(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    om TEXT NOT NULL,
    agent_pubkey TEXT NOT NULL,
    scop TEXT NOT NULL,
    expira REAL NOT NULL,
    sig TEXT NOT NULL
);
"""


class _Conexiune(sqlite3.Connection):
    """`with conectare() as con:` face commit (sau rollback) ȘI închide conexiunea (altfel rămân deschise)."""

    def __exit__(self, *exc):
        try:
            return super().__exit__(*exc)
        finally:
            self.close()


def conectare() -> sqlite3.Connection:
    con = sqlite3.connect(config.db_path(), timeout=15, factory=_Conexiune, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=15000")
    con.execute("PRAGMA synchronous=NORMAL")      # cu WAL: rapid și sigur la o cădere a aplicației
    return con


INDEXURI = """
CREATE INDEX IF NOT EXISTS ix_intalniri_a ON intalniri(a);
CREATE INDEX IF NOT EXISTS ix_intalniri_b ON intalniri(b);
CREATE INDEX IF NOT EXISTS ix_decizii_subiect ON decizii(subiect, id);
CREATE INDEX IF NOT EXISTS ix_provocari_stare ON provocari(stare);
"""


def init_db() -> None:
    with conectare() as con:
        try:
            con.execute("PRAGMA journal_mode=WAL")    # cititorii nu-i mai blochează pe cei care scriu
        except sqlite3.OperationalError:
            print("[db] WAL nepornit acum (baza e folosită de alt proces); merge și fără")
        con.executescript(SCHEMA)
        con.executescript(INDEXURI)


TABELE_DATE = ("telefoane", "sesiuni", "intalniri", "intalniri_respinse", "liste_auz", "sponsorizari",
                "verificati", "decizii", "provocari", "delegari", "garantii_nas", "meta")


def sterge_tot() -> None:
    """Resetare completă pentru demo: golește toate tabelele (inclusiv ceasul și codurile salvate)."""
    with conectare() as con:
        for t in TABELE_DATE:
            con.execute(f"DELETE FROM {t}")


# ---------- meta (de ex. momentul de start al ceasului) ----------

def get_meta(cheie: str):
    with conectare() as con:
        r = con.execute("SELECT valoare FROM meta WHERE cheie=?", (cheie,)).fetchone()
        return r["valoare"] if r else None


def set_meta(cheie: str, valoare: str) -> None:
    with conectare() as con:
        con.execute("INSERT INTO meta(cheie, valoare) VALUES(?, ?) "
                    "ON CONFLICT(cheie) DO UPDATE SET valoare=excluded.valoare", (cheie, valoare))


# ---------- telefoane ----------

def adauga_telefon(id_: str, pubkey_jwk: dict, label: str, buletin: bool, creat_zi: int) -> None:
    with conectare() as con:
        con.execute("INSERT INTO telefoane(id, pubkey_jwk, label, buletin, creat_zi) VALUES(?,?,?,?,?)",
                    (id_, json.dumps(pubkey_jwk, sort_keys=True), label, int(buletin), creat_zi))


def get_telefon(id_: str):
    with conectare() as con:
        r = con.execute("SELECT * FROM telefoane WHERE id=?", (id_,)).fetchone()
        return dict(r) if r else None


def toate_telefoanele() -> list:
    with conectare() as con:
        return [dict(r) for r in con.execute("SELECT * FROM telefoane ORDER BY creat_zi, rowid")]


def seteaza_radacina(id_: str, valoare: bool = True) -> None:
    with conectare() as con:
        con.execute("UPDATE telefoane SET radacina=? WHERE id=?", (int(valoare), id_))


# ---------- întâlniri ----------

def adauga_intalnire(a: str, b: str, zi: int, ora: int, session_id: str,
                     sig_a: str, sig_b: str, nonce: str) -> None:
    with conectare() as con:
        con.execute("INSERT INTO intalniri(a, b, zi, ora, session_id, sig_a, sig_b, nonce) "
                    "VALUES(?,?,?,?,?,?,?,?)", (a, b, zi, ora, session_id, sig_a, sig_b, nonce))


def toate_intalnirile() -> list:
    with conectare() as con:
        return [dict(r) for r in con.execute("SELECT * FROM intalniri ORDER BY id")]


def adauga_intalnire_respinsa(a: str, b: str, zi: int, motiv: str) -> None:
    with conectare() as con:
        con.execute("INSERT INTO intalniri_respinse(a, b, zi, motiv) VALUES(?,?,?,?)", (a, b, zi, motiv))


def intalniri_respinse(n: int = 50) -> list:
    with conectare() as con:
        return [dict(r) for r in con.execute(
            "SELECT a, b, zi, motiv FROM intalniri_respinse ORDER BY id DESC LIMIT ?", (n,))]


def numar_intalniri_toate() -> dict:
    """Numărul de întâlniri pentru fiecare telefon, într-o singură interogare (pentru /admin)."""
    with conectare() as con:
        n = {}
        for r in con.execute("SELECT a AS t, COUNT(*) AS c FROM intalniri GROUP BY a "
                             "UNION ALL SELECT b AS t, COUNT(*) AS c FROM intalniri GROUP BY b"):
            n[r["t"]] = n.get(r["t"], 0) + r["c"]
        return n


def get_verificat(identitate: str):
    with conectare() as con:
        r = con.execute("SELECT * FROM verificati WHERE identitate=?", (identitate,)).fetchone()
        return dict(r) if r else None


def coduri_reguli() -> dict:
    """Ultimul cod de reguli pentru fiecare telefon (dintr-o singură citire)."""
    with conectare() as con:
        return {r["cheie"][len("cod_reguli:"):]: r["valoare"]
                for r in con.execute("SELECT cheie, valoare FROM meta WHERE cheie LIKE 'cod_reguli:%'")}


def salveaza_rezultat(statusuri: dict, coduri_noi: dict, decizii: list) -> None:
    """Scrie statusurile schimbate, codurile noi și jurnalul într-o SINGURĂ tranzacție (rapid la 100+ telefoane)."""
    if not (statusuri or coduri_noi or decizii):
        return
    ts = datetime.now().isoformat(timespec="seconds")
    with conectare() as con:
        con.executemany("INSERT INTO verificati(identitate, din_zi, nivel) VALUES(?,-1,?) "
                        "ON CONFLICT(identitate) DO UPDATE SET nivel=excluded.nivel", list(statusuri.items()))
        con.executemany("INSERT INTO meta(cheie, valoare) VALUES(?, ?) "
                        "ON CONFLICT(cheie) DO UPDATE SET valoare=excluded.valoare",
                        [("cod_reguli:" + k, v) for k, v in coduri_noi.items()])
        con.executemany("INSERT INTO decizii(ts, zi, cod, subiect, detalii) VALUES(?,?,?,?,?)",
                        [(ts, zi, cod, subiect, detalii) for cod, subiect, detalii, zi in decizii])


def numar_intalniri(telefon: str) -> int:
    with conectare() as con:
        return con.execute("SELECT COUNT(*) FROM intalniri WHERE a=? OR b=?", (telefon, telefon)).fetchone()[0]


# ---------- sesiuni de întâlnire ----------

def adauga_sesiune(session_id: str, a: str, nonce: str, ts: float) -> None:
    with conectare() as con:
        con.execute("INSERT INTO sesiuni(session_id, a, nonce, ts, stare) VALUES(?,?,?,?,'astept')",
                    (session_id, a, nonce, ts))


def get_sesiune(session_id: str):
    with conectare() as con:
        r = con.execute("SELECT * FROM sesiuni WHERE session_id=?", (session_id,)).fetchone()
        return dict(r) if r else None


def actualizeaza_sesiune(session_id: str, **campuri) -> None:
    chei = ", ".join(f"{k}=?" for k in campuri)
    with conectare() as con:
        con.execute(f"UPDATE sesiuni SET {chei} WHERE session_id=?", (*campuri.values(), session_id))


# ---------- liste de auz ----------

def adauga_lista_auz(martor: str, zi: int, ora: int, telefoane: list) -> None:
    with conectare() as con:
        con.execute("INSERT INTO liste_auz(martor, zi, ora, telefoane_json) VALUES(?,?,?,?)",
                    (martor, zi, ora, json.dumps(sorted(telefoane))))


def toate_listele_auz() -> list:
    with conectare() as con:
        return [{"martor": r["martor"], "zi": r["zi"], "ora": r["ora"],
                 "telefoane": json.loads(r["telefoane_json"])}
                for r in con.execute("SELECT * FROM liste_auz")]


# ---------- sponsorizări (decizia 1 și 3: nu se șterg niciodată) ----------

def adauga_sponsorizare(martor: str, fin: str, zi: int) -> None:
    with conectare() as con:
        con.execute("INSERT INTO sponsorizari(martor, fin, zi) VALUES(?,?,?)", (martor, fin, zi))


def toate_sponsorizarile() -> list:
    with conectare() as con:
        return [(r["martor"], r["fin"], r["zi"]) for r in con.execute("SELECT * FROM sponsorizari")]


# ---------- verificați (decizia 2: statusul rămâne) ----------

def seteaza_verificat(identitate: str, din_zi: int, nivel: str, fara_continuitate: int = 0) -> None:
    with conectare() as con:
        con.execute("INSERT INTO verificati(identitate, din_zi, nivel, fara_continuitate) VALUES(?,?,?,?) "
                    "ON CONFLICT(identitate) DO UPDATE SET nivel=excluded.nivel, "
                    "fara_continuitate=excluded.fara_continuitate",
                    (identitate, din_zi, nivel, fara_continuitate))


def seteaza_status(identitate: str, nivel: str) -> None:
    """Statusul curent (pentru /admin, /graf.json, /phone). din_zi=-1 înseamnă „încă n-a fost verificat”."""
    with conectare() as con:
        con.execute("INSERT INTO verificati(identitate, din_zi, nivel) VALUES(?,-1,?) "
                    "ON CONFLICT(identitate) DO UPDATE SET nivel=excluded.nivel", (identitate, nivel))


def marcheaza_verificat_din(identitate: str, zi: int) -> None:
    """verificati_noi din motor -> verificati_din (decizia 2). Ziua se scrie o singură dată."""
    with conectare() as con:
        con.execute("INSERT INTO verificati(identitate, din_zi, nivel) VALUES(?,?,'partial') "
                    "ON CONFLICT(identitate) DO UPDATE SET din_zi=excluded.din_zi WHERE verificati.din_zi < 0",
                    (identitate, zi))


def seteaza_identitati(identitate_a: dict) -> None:
    """telefon -> identitatea din motor (reprezentantul grupului, la telefoane contopite)."""
    set_meta("identitate_a", json.dumps(identitate_a, sort_keys=True))


def identitate(telefon_id: str) -> str:
    v = get_meta("identitate_a")
    return (json.loads(v).get(telefon_id) if v else None) or telefon_id


def adauga_cerere_nas(nas: str, fin: str, zi: int) -> int:
    with conectare() as con:
        r = con.execute("SELECT id FROM garantii_nas WHERE nas=? AND fin=? AND stare IN ('cerut','garantat')", (nas, fin)).fetchone()
        if r:
            return r["id"]
        return con.execute("INSERT INTO garantii_nas(nas, fin, stare, zi) VALUES(?,?,'cerut',?)", (nas, fin, zi)).lastrowid


def cerere_nas(id_: int):
    with conectare() as con:
        r = con.execute("SELECT * FROM garantii_nas WHERE id=?", (id_,)).fetchone()
        return dict(r) if r else None


def raspunde_cerere_nas(id_: int, stare: str, sig: str) -> None:
    with conectare() as con:
        con.execute("UPDATE garantii_nas SET stare=?, sig=? WHERE id=?", (stare, sig, id_))


def cereri_nas_pentru(nas: str) -> list:
    with conectare() as con:
        return [dict(r) for r in con.execute("SELECT * FROM garantii_nas WHERE nas=? AND stare='cerut' ORDER BY id", (nas,))]


def cereri_nas_ale(fin: str) -> list:
    with conectare() as con:
        return [dict(r) for r in con.execute("SELECT * FROM garantii_nas WHERE fin=? ORDER BY id", (fin,))]


def garantii_nas() -> set:
    """(nas, fin) pentru garanțiile acceptate: întâlnirea dintre ei contează ca naș imediat (fără cele 3 zile)."""
    with conectare() as con:
        return {(r["nas"], r["fin"]) for r in con.execute("SELECT nas, fin FROM garantii_nas WHERE stare='garantat'")}


def sterge_verificati_din(identitati: list) -> None:
    """Provocare picată: grupul pierde statutul câștigat (decizia 2 nu se mai aplică) și îl recâștigă prin martori.
    Rândul rămâne (statusul curent se rescrie la recalculare), doar ziua verificării se șterge (din_zi = -1)."""
    with conectare() as con:
        con.executemany("UPDATE verificati SET din_zi=-1 WHERE identitate=?", [(i,) for i in identitati])


def seteaza_fara_continuitate(contor: dict) -> None:
    """Înlocuiește contorul vechi cu cel întors de motor (fara_continuitate_zile)."""
    with conectare() as con:
        con.execute("UPDATE verificati SET fara_continuitate=0")
        for ident, n in contor.items():
            con.execute("INSERT INTO verificati(identitate, din_zi, nivel, fara_continuitate) VALUES(?,-1,'gri',?) "
                        "ON CONFLICT(identitate) DO UPDATE SET fara_continuitate=excluded.fara_continuitate",
                        (ident, int(n)))


def sterge_verificat(identitate: str) -> None:
    with conectare() as con:
        con.execute("DELETE FROM verificati WHERE identitate=?", (identitate,))


def toti_verificatii() -> dict:
    with conectare() as con:
        return {r["identitate"]: dict(r) for r in con.execute("SELECT * FROM verificati")}


def ultimul_cod_reguli(identitate: str):
    return get_meta("cod_reguli:" + identitate)


def seteaza_ultimul_cod_reguli(identitate: str, cod: str) -> None:
    set_meta("cod_reguli:" + identitate, cod)


def adauga_provocare(cod: str, start: float, termen: float, grup: list) -> int:
    with conectare() as con:
        cur = con.execute("INSERT INTO provocari(cod, termen, grup_json, raspunsuri_json, stare) VALUES(?,?,?,?,'activa')",
                          (cod, termen, json.dumps(sorted(grup)), json.dumps({"start": start})))
        return cur.lastrowid


def provocari(stare: str | None = None) -> list:
    with conectare() as con:
        q = "SELECT * FROM provocari" + (" WHERE stare=?" if stare else "") + " ORDER BY id DESC"
        return [{**dict(r), "grup": json.loads(r["grup_json"]), "raspunsuri": json.loads(r["raspunsuri_json"])}
                for r in con.execute(q, (stare,) if stare else ())]


def inchide_provocare(id_: int, stare: str, raspunsuri: dict) -> None:
    with conectare() as con:
        con.execute("UPDATE provocari SET stare=?, raspunsuri_json=? WHERE id=?", (stare, json.dumps(raspunsuri), id_))


def intalniri_cu_timp() -> list:
    """Întâlnirile acceptate, cu momentul real (din sesiune), pentru provocarea simultană."""
    with conectare() as con:
        return [dict(r) for r in con.execute(
            "SELECT i.a, i.b, s.ts AS t FROM intalniri i JOIN sesiuni s ON s.session_id=i.session_id")]


def adauga_delegare(om: str, agent_jwk: dict, scop: str, expira: float, sig: str) -> None:
    with conectare() as con:
        con.execute("INSERT INTO delegari(om, agent_pubkey, scop, expira, sig) VALUES(?,?,?,?,?)",
                    (om, json.dumps(agent_jwk, sort_keys=True), scop, expira, sig))


def delegari_agent(amprenta_agent: str) -> list:
    with conectare() as con:
        rez = []
        for r in con.execute("SELECT * FROM delegari ORDER BY id DESC"):
            jwk = json.loads(r["agent_pubkey"])
            if f'{jwk["x"]}.{jwk["y"]}' == amprenta_agent:
                rez.append({**dict(r), "agent_jwk": jwk})
        return rez


def grupuri_provocare_esuata() -> list:
    with conectare() as con:
        return [set(json.loads(r["grup_json"])) for r in
                con.execute("SELECT grup_json FROM provocari WHERE stare='esuata'")]


def pastrati_provocari() -> set:
    """Din fiecare grup care a picat provocarea: identitatea păstrată (cea cu cea mai multă încredere)."""
    with conectare() as con:
        return {json.loads(r["raspunsuri_json"]).get("pastrat") for r in
                con.execute("SELECT raspunsuri_json FROM provocari WHERE stare='esuata'")} - {None}


# ---------- decizii (jurnalul pentru /admin) ----------

def log_decizie(cod: str, subiect: str, detalii: str, zi: int) -> None:
    with conectare() as con:
        con.execute("INSERT INTO decizii(ts, zi, cod, subiect, detalii) VALUES(?,?,?,?,?)",
                    (datetime.now().isoformat(timespec="seconds"), zi, cod, subiect, detalii))


def ultimele_decizii(n: int = 50) -> list:
    with conectare() as con:
        return [dict(r) for r in con.execute(
            "SELECT ts, zi, cod, subiect, detalii FROM decizii ORDER BY id DESC LIMIT ?", (n,))]


def numara_tot() -> dict:
    """Totaluri pentru /prezentare, dintr-o singură conexiune."""
    with conectare() as con:
        return {
            "intalniri": con.execute("SELECT COUNT(*) FROM intalniri").fetchone()[0],
            "intalniri_respinse": con.execute("SELECT COUNT(*) FROM intalniri_respinse").fetchone()[0],
            "delegari": con.execute("SELECT COUNT(*) FROM delegari").fetchone()[0],
            "coduri": {r["cod"]: r["n"] for r in con.execute("SELECT cod, COUNT(*) AS n FROM decizii GROUP BY cod")},
        }


def ultimul_cod(subiect: str):
    with conectare() as con:
        r = con.execute("SELECT cod FROM decizii WHERE subiect=? ORDER BY id DESC LIMIT 1",
                        (subiect,)).fetchone()
        return r["cod"] if r else None
