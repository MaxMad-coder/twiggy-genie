import asyncio
import logging
from ..core.config import get_settings
from ..core.db import SessionLocal
from . import orders

log = logging.getLogger("simulator")


async def run_simulator(stop: asyncio.Event) -> None:
    """Background loop. State lives in DB (placed_at) so a restart just resumes; reads also advance lazily."""
    interval = max(2, get_settings().simulator_step_seconds // 4)
    while not stop.is_set():
        try:
            def _tick():
                with SessionLocal() as db:
                    return orders.tick_all(db)
            await asyncio.to_thread(_tick)
        except Exception:  # never kill the loop
            log.exception("simulator tick failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
