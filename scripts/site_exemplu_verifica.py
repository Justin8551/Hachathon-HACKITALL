"""Un site oarecare verifică o atestare Ești uman?, fără să știe nimic despre rețeaua noastră (~15 rânduri utile).

    python scripts/site_exemplu_verifica.py https://<serverul> atestare.json forum.exemplu.ro nonce-ul-meu

Cheile publice se citesc o dată de la /.well-known/esti-uman.json; verificarea e locală.
"""
import json
import sys
import time
import urllib.request

from app.rules.atestare import verifica

server, fisier, site, nonce = sys.argv[1:5]
chei = {k["kid"]: k for k in json.load(urllib.request.urlopen(server.rstrip("/") + "/.well-known/esti-uman.json"))["keys"]}
atestare = json.load(open(fisier))
ok, motiv, mesaj = verifica(atestare, chei, site, nonce, int(time.time()), status_minim="deplin")
print("OM VERIFICAT" if ok else f"RESPINS ({motiv})", "-", mesaj and mesaj["status"])
