"""Setările aplicației, citite din .env (sau din variabilele de mediu)."""
import os

from dotenv import load_dotenv

load_dotenv()


def demo_zi_secunde() -> int:
    return int(os.environ.get("DEMO_ZI_SECUNDE", "60"))


def proba_zile() -> int:
    return int(os.environ.get("PROBA_ZILE", "14"))


def db_path() -> str:
    return os.environ.get("DB_PATH", "hackathon.db")


def stat_key_path() -> str:
    return os.environ.get("STAT_KEY_PATH", "keys/stat.pem")


def admin_token() -> str:
    return os.environ.get("ADMIN_TOKEN", "schimba-ma")


def provocare_auto_implicit() -> bool:
    """Provocările pornesc singure? (se poate schimba și din /admin, fără repornire)"""
    return os.environ.get("PROVOCARE_AUTO", "1") != "0"
