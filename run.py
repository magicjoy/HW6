"""Run locally: python run.py (install requirements first)."""
import os

from waitress import serve
from app.web import create_app

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    print(f"오늘 뭐 먹지: http://127.0.0.1:{port}", flush=True)
    serve(create_app(), host=os.getenv("HOST", "127.0.0.1"), port=port, threads=8)
