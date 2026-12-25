import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app.seed.loader import init_db, seed
from app.core.db import SessionLocal

if __name__ == "__main__":
    init_db()
    with SessionLocal() as s:
        print(seed(s))
