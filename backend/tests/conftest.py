import os
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg2://twiggy:twiggy@localhost:5432/twiggy_test")
import pytest
from app.core.db import Base, engine, SessionLocal
from app.seed.loader import seed


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        seed(s)
    yield


@pytest.fixture()
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture(scope="session")
def base(_schema):
    """One live uvicorn server for the whole test session (MCP session manager may start only once per process)."""
    import socket, threading, time, httpx, uvicorn
    from app.main import app
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True); t.start()
    for _ in range(100):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health").status_code == 200: break
        except Exception: time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True; t.join(5)
