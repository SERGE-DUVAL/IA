"""Serveur de développement local : l'API de main.py + les fichiers de public/.

    uvicorn dev:app --reload      puis ouvrir http://localhost:8000
"""

from fastapi.staticfiles import StaticFiles

from assistant.config import PUBLIC_DIR
from main import app

app.mount("/", StaticFiles(directory=PUBLIC_DIR), name="public")
