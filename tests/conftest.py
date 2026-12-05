"""Fiecare test primește o bază de date și o cheie „stat” temporare, ca să nu atingă datele reale."""
import pytest


@pytest.fixture(autouse=True)
def mediu_temporar(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("STAT_KEY_PATH", str(tmp_path / "keys" / "stat.pem"))
    monkeypatch.setenv("DEMO_ZI_SECUNDE", "60")
    from app import db
    db.init_db()
    yield
