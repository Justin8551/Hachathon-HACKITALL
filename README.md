# Hackathon 2080 · Cele trei chei

Specificația: `docs/00_context_comun.md` și documentul PDF din `docs/`.

## Pornire
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # apoi schimbă ADMIN_TOKEN
pytest -q
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Verificare: `http://127.0.0.1:8000/health`.

## Branch-uri
`justin/backend` · `tibi/reguli` · `aylin/demo`. În `main` intră doar ce trece de `pytest -q`.
