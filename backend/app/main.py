from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import asyncio
from .api import auth as auth_api, catalog as catalog_api, commerce as commerce_api, genie as genie_api
from .services.simulator import run_simulator
from .mcp_server.server import build_mcp_app, mcp
from .core.config import get_settings
from .core.errors import DomainError
from .core.db import SessionLocal
from .models import Restaurant
from .seed.loader import init_db, seed


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:  # first boot on an empty DB: import the full dataset
        if db.query(Restaurant).count() == 0:
            seed(db)
    stop = asyncio.Event()
    task = asyncio.create_task(run_simulator(stop))
    try:
        async with mcp.session_manager.run():
            yield
    finally:
        stop.set()
        await task


app = FastAPI(title="Twiggy Commerce API", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["*"])


@app.exception_handler(DomainError)
async def domain_error(_: Request, e: DomainError):
    return JSONResponse(status_code=e.status, content={"error": e.to_dict()})


@app.get("/health")
def health():
    return {"status": "ok"}


app.include_router(auth_api.router)
app.include_router(catalog_api.router)
app.include_router(commerce_api.router)
app.include_router(genie_api.router)

# MCP (Streamable HTTP) at /mcp; mounted last so /api/* and /health take precedence.
app.mount("/", build_mcp_app())
