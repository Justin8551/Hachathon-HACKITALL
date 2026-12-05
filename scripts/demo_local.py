"""Porneste DOAR pagina /demo, fara backend-ul lui Justin, ca s-o vezi in browser cu ?mock=1.

Rulare (din radacina repo-ului):  python3 scripts/demo_local.py
Apoi deschide in browser:         http://localhost:8000/demo?mock=1
Oprire: Ctrl+C. Pe scena se foloseste app/main.py al lui Justin, nu acest fisier.
"""
import os
import sys

import uvicorn
from fastapi import FastAPI

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.routers import demo  # noqa: E402

app = FastAPI(title="demo local (Aylin)")
app.include_router(demo.router)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
