"""Fiecare test primește o bază de date și o cheie „stat” temporare, ca să nu atingă datele reale."""
import os

import pytest

# Testele verifică regulile complete: modul demo din .env nu se aplică aici.
os.environ["MOD_DEMO"] = "0"
os.environ["PROBA"] = "14"
os.environ["PROBA_ZILE"] = "14"
os.environ["RADACINI_SCUTITE_SPONSOR"] = "0"


@pytest.fixture(autouse=True)
def mediu_temporar(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("STAT_KEY_PATH", str(tmp_path / "keys" / "stat.pem"))
    monkeypatch.setenv("DEMO_ZI_SECUNDE", "60")
    from app import db
    db.init_db()
    yield
