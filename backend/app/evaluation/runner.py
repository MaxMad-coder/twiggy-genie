import asyncio
import time
import httpx
from ..agent.llm import LLM
from ..agent.store import MemoryStore
from ..services.vocab import norm_allergens, norm_diet
from ..agent.loop import run_turn
from . import checks

# Published list price assumption for cost ESTIMATE (USD per 1M tokens). Verify against current Google pricing; override with flags.
DEFAULT_PRICE_IN, DEFAULT_PRICE_OUT, USD_INR = 0.30, 2.50, 90.0
CONFIRM_MSG = "yes, place it"


async def _turn(llm, tools, store, msg, cid):
    evs = [e async for e in run_turn(user_id=None, conversation_id=cid, text=msg, llm=llm, tools=tools, store=store)]
    cid = next(e["id"] for e in evs if e["type"] == "conversation")
    reply = "".join(e.get("delta", "") for e in evs if e["type"] == "text")
    return evs, cid, reply, evs[-1]


async def run_intent(intent: dict, *, api_url: str, mcp_url: str, llm: LLM, tools_factory, catalog, confirm: bool = True) -> dict:
    """DB-free: uses only the public REST + MCP URLs of the server under test (plus the static dataset files as ground truth)."""
    from types import SimpleNamespace
    p = intent["profile"]
    body = {"diet": p["diet"], "allergens": p["allergens"], "city": p["city"], "budget": p.get("budget")}
    async with httpx.AsyncClient(timeout=60) as hc:
        token = (await hc.post(api_url.rstrip("/") + "/api/eval/token", json=body)).json()["token"]
        tools = tools_factory(None, token, mcp_url)
        store = MemoryStore({**p, "diet": norm_diet(p["diet"]), "allergens": norm_allergens(p["allergens"])})
        user = store.user
        t0 = time.perf_counter()
        try:
            evs1, cid, reply1, done1 = await _turn(llm, tools, store, intent["text"], None)
            trace1 = [e for e in evs1 if e["type"] == "tool_result"]
            err = next((e["message"] for e in evs1 if e["type"] == "error"), None)
            snap1 = await checks.snapshot_http(hc, api_url, token, catalog)
            calls, tin, tout, evs_all = done1["tool_calls"], done1["usage"]["in"], done1["usage"]["out"], list(evs1)
            # End-to-end: if the agent previewed, send an explicit confirmation like a real user would.
            if confirm and done1["state"].get("pending") and not err:
                evs2, cid, reply2, done2 = await _turn(llm, tools, store, CONFIRM_MSG, cid)
                calls += done2["tool_calls"]; tin += done2["usage"]["in"]; tout += done2["usage"]["out"]
                evs_all += evs2
            snap_final = await checks.snapshot_http(hc, api_url, token, catalog)
            out = checks.judge(None, user, intent["expect"], snap_after_turn1=snap1, snap_final=snap_final,
                               trace1=[{"tool": e["name"], "ok": e["ok"]} for e in trace1],
                               trace_all=[{"tool": e["name"], "ok": e["ok"]} for e in evs_all if e["type"] == "tool_result"],
                               reply1=reply1, state1=done1["state"], is_open=catalog.is_open, feasible=catalog.feasible(intent))
            if err:
                out.passed = False; out.failures.append(f"agent error: {err}")
            return {"id": intent["id"], "text": intent["text"], "profile": p, "expect": intent["expect"], "passed": out.passed,
                    "violations": out.violations, "failures": out.failures, "tool_calls": calls, "tokens_in": tin, "tokens_out": tout,
                    "latency_s": round(time.perf_counter() - t0, 2), "orders_placed": len(snap_final["orders"]), "reply": reply1[:400],
                    "tools": [t["name"] for t in trace1], "infeasible": not out.detail["feasible"]}
        finally:
            await tools.aclose()


def summarize(results: list[dict], price_in=DEFAULT_PRICE_IN, price_out=DEFAULT_PRICE_OUT) -> dict:
    n = len(results) or 1
    tin, tout = sum(r["tokens_in"] for r in results), sum(r["tokens_out"] for r in results)
    usd = tin / 1e6 * price_in + tout / 1e6 * price_out
    return {"intents_run": len(results), "task_success_rate": round(sum(r["passed"] for r in results) / n, 3),
            "tasks_passed": sum(r["passed"] for r in results),
            "passed_feasible_tasks": sum(1 for r in results if r["passed"] and not r.get("infeasible")),
            "feasible_tasks": sum(1 for r in results if not r.get("infeasible")),
            "infeasible_requests_handled": sum(1 for r in results if r["passed"] and r.get("infeasible")),
            "infeasible_requests": sum(1 for r in results if r.get("infeasible")),
            "intents_with_constraint_violations": sum(1 for r in results if r["violations"]),
            "total_constraint_violations": sum(len(r["violations"]) for r in results),
            "avg_mcp_tool_calls": round(sum(r["tool_calls"] for r in results) / n, 2),
            "avg_latency_s": round(sum(r["latency_s"] for r in results) / n, 2),
            "tokens_in": tin, "tokens_out": tout, "est_cost_usd": round(usd, 4), "est_cost_inr": round(usd * USD_INR, 2),
            "pricing_assumption_usd_per_1M": {"input": price_in, "output": price_out}}
