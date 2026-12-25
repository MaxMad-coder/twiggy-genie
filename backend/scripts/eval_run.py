#!/usr/bin/env python
"""Reproducible end-to-end evaluation of Genie over the supplied intents.

  export GEMINI_API_KEY=...        # no database access or JWT secret needed
  python scripts/eval_run.py --api-url http://localhost:8000 --mcp-url http://localhost:8000/mcp --limit 40

Each intent: fresh eval user (POST /api/eval/token) -> agent talks to the LIVE /mcp server over Streamable HTTP ->
programmatic judges inspect the server's cart/orders via REST + the static dataset. Writes docs/eval_results.json + docs/EVAL_RESULTS.md. Never fabricates numbers."""
import argparse, asyncio, json, pathlib, sys, datetime
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.agent.llm import GeminiLLM
from app.agent.tools import HttpTools
from app.core.config import get_settings
from app.evaluation.checks import StaticCatalog
from app.evaluation.runner import DEFAULT_PRICE_IN, DEFAULT_PRICE_OUT, run_intent, summarize


def md(summary, results, model, stamp):
    L = [f"# Genie evaluation results", "", f"- Model: `{model}`  - Run: {stamp}", f"- Intents run: **{summary['intents_run']}**",
         f"- Task success rate: **{summary['task_success_rate']*100:.1f}%** ({summary['tasks_passed']}/{summary['intents_run']})",
         f"  - feasible requests completed: {summary['passed_feasible_tasks']}/{summary['feasible_tasks']}; requests with no matching dish in the dataset handled correctly (explained, nothing unsafe added): {summary['infeasible_requests_handled']}/{summary['infeasible_requests']}",
         f"- Constraint violations: **{summary['total_constraint_violations']}** (in {summary['intents_with_constraint_violations']} intents)",
         f"- Avg MCP tool calls / intent: **{summary['avg_mcp_tool_calls']}**", f"- Avg latency / intent: **{summary['avg_latency_s']} s**",
         f"- Tokens: {summary['tokens_in']} in / {summary['tokens_out']} out; est. cost **${summary['est_cost_usd']}** (~₹{summary['est_cost_inr']}) "
         f"at assumed ${summary['pricing_assumption_usd_per_1M']['input']}/{summary['pricing_assumption_usd_per_1M']['output']} per 1M tokens (estimate).", "",
         "| # | request | pass | violations | failures | tools | s |", "|---|---|---|---|---|---|---|"]
    for r in results:
        L.append(f"| {r['id']} | {r['text'][:60]} | {'✅' if r['passed'] else '❌'} | {', '.join(r['violations']) or '-'} | {'; '.join(r['failures']) or '-'} | {r['tool_calls']} | {r['latency_s']} |")
    return "\n".join(L) + "\n"


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-url", default="http://localhost:8000"); ap.add_argument("--mcp-url", default="http://localhost:8000/mcp")
    ap.add_argument("--limit", type=int, default=40); ap.add_argument("--ids", default="")
    ap.add_argument("--price-in", type=float, default=DEFAULT_PRICE_IN); ap.add_argument("--price-out", type=float, default=DEFAULT_PRICE_OUT)
    ap.add_argument("--extra", action="store_true", help="also run data/extra_intents.json (feasible >₹2000 path)")
    ap.add_argument("--sleep", type=float, default=2.0, help="seconds between intents (free-tier rate limits)")
    ap.add_argument("--out", default=str(ROOT.parent / "docs"))
    a = ap.parse_args()
    intents = json.loads((ROOT / "data" / "intents.json").read_text())
    if a.ids: intents = [i for i in intents if i["id"] in {int(x) for x in a.ids.split(",")}]
    intents = intents[: a.limit]
    if a.extra: intents += json.loads((ROOT / "data" / "extra_intents.json").read_text())
    llm = GeminiLLM()
    catalog = StaticCatalog(ROOT / "data")
    results = []
    for it in intents:
        for attempt in range(3):
            try:
                r = await run_intent(it, api_url=a.api_url, mcp_url=a.mcp_url, llm=llm, tools_factory=lambda uid, tok, url: HttpTools(url, tok), catalog=catalog)
                break
            except Exception as e:  # network / quota: retry, then record as failed (never skipped silently)
                r = {"id": it["id"], "text": it["text"], "profile": it["profile"], "expect": it["expect"], "passed": False, "violations": [],
                     "failures": [f"harness error: {type(e).__name__}: {str(e)[:150]}"], "tool_calls": 0, "tokens_in": 0, "tokens_out": 0,
                     "latency_s": 0, "orders_placed": 0, "reply": "", "tools": []}
                await asyncio.sleep(5 * (attempt + 1))
        results.append(r)
        print(f"[{r['id']:>3}] {'PASS' if r['passed'] else 'FAIL'}{' (infeasible request)' if r.get('infeasible') else ''} {r['text'][:50]!r} {r['failures'] or ''} {r['violations'] or ''}", flush=True)
        if not r['passed']: print(f"       reply: {r['reply'][:200]!r} tools={r['tools']}", flush=True)
        await asyncio.sleep(a.sleep)
    s = summarize(results, a.price_in, a.price_out)
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    out = pathlib.Path(a.out); out.mkdir(exist_ok=True, parents=True)
    (out / "eval_results.json").write_text(json.dumps({"summary": s, "model": get_settings().gemini_model, "run_at": stamp, "results": results}, indent=1))
    (out / "EVAL_RESULTS.md").write_text(md(s, results, get_settings().gemini_model, stamp))
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
