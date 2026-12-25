import asyncio
import time
from typing import AsyncIterator
from ..core.config import get_settings
from ..core.db import SessionLocal
from ..models import Message, User
from . import state as st
from .gate import check_place_allowed
from .llm import LLM
from .prompts import build_system

MAX_STEPS = 8
FALLBACK = "I couldn't finish that request. Could you rephrase or give a bit more detail?"


def _load(user_id: int, conversation_id: str | None):
    with SessionLocal() as db:
        user = db.get(User, user_id)
        conv = st.get_or_create(db, user_id, conversation_id)
        return user, conv.id, dict(conv.state or {}), st.history(conv)


def _save(conv_id: str, state: dict, user_text: str, reply: str, trace: list):
    with SessionLocal() as db:
        from ..models import Conversation
        conv = db.get(Conversation, conv_id)
        conv.state = dict(state)  # reassign so JSON change is detected
        db.add(Message(conversation_id=conv_id, role="user", content=user_text))
        db.add(Message(conversation_id=conv_id, role="assistant", content=reply, tool_trace=trace))
        db.commit()


def public_state(state: dict) -> dict:
    return {k: state.get(k) for k in ("cart", "pending", "constraints", "last_order_id", "turn")}


async def run_turn(*, user_id: int | None, conversation_id: str | None, text: str, llm: LLM, tools, store=None) -> AsyncIterator[dict]:
    t_start = time.perf_counter()
    from .store import DBStore
    store = store or DBStore()
    user, conv_id, state, hist = await asyncio.to_thread(store.load, user_id, conversation_id)
    state["turn"] = state.get("turn", 0) + 1
    yield {"type": "conversation", "id": conv_id}
    trace: list[dict] = []
    usage = {"in": 0, "out": 0}
    reply_parts: list[str] = []
    final = False
    try:
        tool_defs = await tools.list_tools()
        convo = llm.start(hist, text)
        for _ in range(MAX_STEPS):
            calls, step_text = [], []
            async for ev in llm.step(convo, build_system(user, state), tool_defs):
                if ev["type"] == "text":
                    step_text.append(ev["delta"]); reply_parts.append(ev["delta"]); yield ev
                elif ev["type"] == "tool_call":
                    calls.append(ev); yield ev
                elif ev["type"] == "usage":
                    usage["in"] += ev["in"]; usage["out"] += ev["out"]
            if not calls:
                final = True
                break
            results = []
            for c in calls:
                args, t0 = dict(c["args"]), time.perf_counter()
                if c["name"] == "place_order":
                    ok, msg = check_place_allowed(state, text, args.get("confirmation_id"))
                    if not ok:
                        res = {"ok": False, "error": {"code": "user_confirmation_required", "message": msg}}
                    else:  # high-value flag is derived from server state, never trusted from the LLM
                        args["confirm_high_value"] = bool(state["pending"]["requires_extra"])
                        res = await tools.call("place_order", args)
                else:
                    res = await tools.call(c["name"], args)
                ms = round((time.perf_counter() - t0) * 1000)
                st.apply_tool_result(state, c["name"], args, res)
                payload = res["data"] if res["ok"] else {"error": res["error"]}
                trace.append({"tool": c["name"], "args": args, "ok": res["ok"], "latency_ms": ms,
                              "error_code": None if res["ok"] else res["error"].get("code")})
                yield {"type": "tool_result", "id": c["id"], "name": c["name"], "ok": res["ok"], "latency_ms": ms,
                       "data": payload}
                if res["ok"] and c["name"] in ("add_to_cart", "view_cart", "preview_order"):
                    d = res["data"]
                    yield {"type": "cart", "cart": d.get("cart", d)}
                if res["ok"] and c["name"] in ("place_order", "cancel_order"):
                    yield {"type": "order", "order": res["data"]}
                results.append({"id": c["id"], "name": c["name"], "response": payload})
            llm.add_tool_results(convo, results)
        reply = "".join(reply_parts).strip()
        # Deterministic high-value warning: never rely on the LLM to mention the threshold.
        p = state.get("pending")
        if p and p["requires_extra"] and p["turn"] == state["turn"]:
            s = get_settings()
            if str(p["total"]) not in reply.replace(",", ""):
                note = (f"\n\n⚠️ This order totals ₹{p['total']}, above ₹{s.high_value_threshold}. "
                        "Please explicitly confirm that you want to place it.")
                reply += note
                yield {"type": "text", "delta": note}
        if not reply:
            reply = FALLBACK
            yield {"type": "text", "delta": reply}
    except Exception as e:  # LLM/network failure: report, keep state
        reply = "".join(reply_parts).strip() or "Sorry, the assistant hit an error. Please try again."
        yield {"type": "error", "message": f"{type(e).__name__}: {str(e)[:300]}"}
    await asyncio.to_thread(store.save, conv_id, state, text, reply, trace)
    yield {"type": "done", "usage": usage, "tool_calls": len(trace), "latency_ms": round((time.perf_counter() - t_start) * 1000),
           "state": public_state(state)}
