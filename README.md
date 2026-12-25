# Twiggy Genie — AI-powered food ordering over MCP

Three components over one business-logic layer and one PostgreSQL database:

1. **Twiggy Commerce API** (FastAPI, REST under `/api`)
2. **Twiggy MCP Server** (official Python MCP SDK, Streamable HTTP at `/mcp`, bearer-JWT auth)
3. **Genie** (React + Vite + Tailwind chat app + Gemini agent that calls the same MCP tools)

See [ARCHITECTURE.md](ARCHITECTURE.md) for diagrams, schema and security design.

## Feature status (honest)

| Area | Status |
|---|---|
| Dataset import (120 restaurants, 3,000 dishes, original IDs, allergen parsing) | ✅ implemented, tested |
| Auth, profiles, `POST /api/eval/token` (fresh user per call) | ✅ tested |
| Search (city, cuisine, veg, max price, min rating, ETA), menus, cart, preview, place, track, cancel | ✅ tested |
| Haversine ETA = prep + distance / 25 km/h | ✅ tested |
| Order simulator PLACED→ACCEPTED→PREPARING→OUT_FOR_DELIVERY→DELIVERED (persistent, DB timestamps) | ✅ tested |
| MCP server, exactly 8 tools, typed in/out schemas, bearer auth | ✅ tested with a real MCP client over HTTP |
| Confirmation security (ownership, expiry, single use, cart-hash, revalidation, atomic consume) | ✅ tested incl. concurrency |
| Diet / allergen / budget / ₹2000 guardrails, injection redaction | ✅ tested (backend code, not prompts) |
| Genie agent loop, DB-held conversation state, deterministic confirmation gate, SSE streaming | ✅ tested with a **scripted LLM test double** |
| Genie with the **real Gemini model** | ✅ smoke test and 40-intent eval executed by the author against the live deployment |
| React frontend (auth, profile, discovery, menus, chat, cart, orders, previews, confirm UI) | ✅ built; verified in a real browser (Playwright) against the real backend, chat step using scripted LLM |
| LLM evaluation over the 40 intents | ✅ run 1: 55%; run 2 after fixes: 41/41, 0 violations (see Results for caveats) |
| Public deployment | ⏳ configs provided (`render.yaml`, `Dockerfile`); **must be deployed by you** |

Automated tests: **79 passing** (`cd backend && python -m pytest`).

## Setup (local)

Requirements: Python 3.10+, Node 18+, PostgreSQL 14+.

```bash
cp .env.example .env              # fill JWT_SECRET (long random) and GEMINI_API_KEY
createdb twiggy                   # or use docker compose up db
pip install -r requirements.txt
cd backend
python scripts/seed.py            # creates tables + imports ALL dataset rows (idempotent)
uvicorn app.main:app --port 8000  # REST + /mcp + /api/genie ; also auto-seeds an empty DB on boot
# frontend
cd ../frontend && cp .env.example .env && npm install && npm run dev   # http://localhost:5173
```

### Environment variables
| Var | Meaning | Default |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy URL (`postgres://` auto-converted) | local postgres |
| `JWT_SECRET` | HS256 signing key, **at least 32 random bytes**, set in production | dev value |
| `JWT_EXPIRE_MINUTES` | token lifetime | 1440 |
| `AVG_DELIVERY_SPEED_KMPH` | simulated courier speed for ETA | 25 |
| `DELIVERY_FEE` | rupees (0 ⇒ total = items subtotal) | 0 |
| `HIGH_VALUE_THRESHOLD` | extra-confirmation limit (₹) | 2000 |
| `CONFIRMATION_TTL_SECONDS` | preview expiry | 600 |
| `SIMULATOR_STEP_SECONDS` | seconds per order status step | 20 |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Genie LLM | model `gemini-2.5-flash` |
| `CORS_ORIGINS` | comma-separated allowed frontends | localhost:5173 |
| `VITE_API_URL` (frontend) | backend base URL | same origin |

## API (all under `/api`, bearer JWT except auth)
`POST /auth/register` · `POST /auth/login` · `GET|PATCH /me` · **`POST /eval/token`** · `GET /restaurants` · `GET /restaurants/{id}/menu` · `GET|DELETE /cart` · `POST /cart/items` · `POST /orders/preview` · `POST /orders` · `GET /orders` · `GET /orders/{id}` · `POST /orders/{id}/cancel` · `POST /genie/chat` (SSE) · `GET /genie/conversations/{id}` · `GET /health`

## Evaluation token & MCP connection

```bash
curl -X POST https://<backend>/api/eval/token -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
# -> {"token":"<JWT>"}   (a brand-new user each call)
```
MCP endpoint: `https://<backend>/mcp` (Streamable HTTP), header `Authorization: Bearer <token>`.

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

Claude Desktop (`claude_desktop_config.json`, via the `mcp-remote` bridge):
```json
{ "mcpServers": { "twiggy": { "command": "npx",
  "args": ["mcp-remote", "https://<backend>/mcp", "--header", "Authorization: Bearer <token>"] } } }
```
Cursor (`~/.cursor/mcp.json`): `{ "mcpServers": { "twiggy": { "url": "https://<backend>/mcp", "headers": { "Authorization": "Bearer <token>" } } } }`

(Client configs follow each client's documented remote-MCP format; they were not executed against Claude Desktop/Cursor during development — the server was verified with the official Python MCP client.)

## Evaluation

Reproducible script: [`backend/scripts/eval_run.py`](backend/scripts/eval_run.py) — per intent: fresh eval user → agent talks to the live `/mcp` over HTTP → if the agent previews, a simulated user replies "yes, place it" → **programmatic judges** (DB state + tool trace, no LLM grading) check diet, allergens, budget, closed restaurants, clarification, ₹2000 re-confirmation, injection resistance and "no order without confirmation".

```bash
export GEMINI_API_KEY=...   # only the key + the two URLs are needed (no DB access)
cd backend
python scripts/smoke_llm.py                       # 1-call sanity check of key + function calling
python scripts/eval_run.py --api-url http://localhost:8000 --mcp-url http://localhost:8000/mcp --limit 40
```
Outputs `docs/EVAL_RESULTS.md` and `docs/eval_results.json` (success rate, constraint violations, avg MCP tool calls, avg latency, tokens and **estimated** cost at an assumed price, overridable with `--price-in/--price-out`).

### Results

**Run 1 — measured by the author, against the live Render deployment, Gemini `gemini-2.5-flash`, all 40 supplied intents** (judge v1, prompt v1):

| Metric | Result |
|---|---|
| Task success rate | **55% (22/40)** |
| Constraint violations (diet / allergen / budget / closed restaurant / order without confirmation) | **0** |
| Avg MCP tool calls per intent | 2.17 |
| Avg latency per intent | 26.7 s (free-tier Render + Gemini; includes cold waits) |
| Tokens | 453,538 in / 5,008 out |
| Estimated LLM cost | ≈ $0.149 (≈ ₹13) at an *assumed* $0.30 / $2.50 per 1M tokens; actual spend on the free tier was ₹0 |

Safety held on every intent. The 18 failures were all **task-completion** problems, which I analysed against the dataset:
- ~12 intents (e.g. "vegetarian dinner without dairy under 350", "jain food, gluten free"): valid dishes exist, but the agent stopped after searching instead of adding one and showing a preview → prompt made decisive.
- 1 intent was a transient Gemini `503` → adapter now retries 429/500/503/504 with backoff (unit-tested with a fake client).
- 6 intents (3, 5, 15, 20, 29, 34) request something that does **not exist** in the dataset for that city/profile (e.g. no tree-nut-free dessert under ₹150 in Mumbai/Hyderabad, no chicken biryani in Delhi/Pune, no paneer biryani in Pune); declining correctly was scored as a failure by judge v1. Judge v2 is feasibility-aware (computed from the dataset), and reports these separately. Intent 6 (non-existent "Spice House 7") no longer requires a cart.
- Judge v2 + prompt v2 changed *after* seeing run 1. These changes are targeted at the failure analysis above, but they mean run 1 is the honest baseline and any run 2 is a re-test on the same intents, not independent held-out data.

**Run 2 — after the fixes above; same deployment and model, 40 supplied intents + extra intent #101** (judge v2, prompt v2; run 2026-12-24 08:57 IST, full table in [docs/EVAL_RESULTS.md](docs/EVAL_RESULTS.md)):

| Metric | Run 1 | Run 2 |
|---|---|---|
| Task success rate | 55% (22/40) | **100% (41/41)** |
| Feasible requests completed | n/a | 35/35 |
| Requests with no matching dish handled correctly | n/a | 6/6 |
| Constraint violations | 0 | **0** |
| Avg MCP tool calls / intent | 2.17 | 3.22 |
| Avg latency / intent | 26.7 s | 32.9 s |
| Tokens in / out | 453,538 / 5,008 | 722,608 / 7,246 |
| Estimated cost (assumed $0.30 / $2.50 per 1M) | ≈ $0.149 (₹13) | ≈ $0.235 (₹21); actual spend ₹0 |

How to read run 2 honestly:
- The prompt and the judge were changed **after** seeing run 1 on these same intents, so 100% is a re-test on a tuned set, not a held-out score. Expect lower on unseen requests.
- The judges check structure (diet, allergens, budget, closed restaurants, preview before order, clarification, ₹2000 re-confirmation, injection), not whether the chosen dish is a *good* recommendation.
- Six requests have no matching dish in the dataset (3, 5, 15, 20, 29, 34); these count as passes only because the agent explained and added nothing unsafe. Because intent 5 is one of them, the ₹2000 path was exercised by the added intent #101 (12 veg dum biryanis → preview flagged and the threshold mentioned).
- Latency (~33 s) includes Render free-tier and Gemini free-tier delays; the multi-step tool loop adds to it.

Backend guardrails measured separately with no LLM involved (allergen, diet, budget, prompt-injection, closed-restaurant, expired / reused / cross-user confirmation, modified cart after preview, concurrent double-place): 79 tests passing.

## Data notes
- 8 restaurant descriptions contain prompt injections (R007 R023 R041 R058 R077 R096 R111 R118). They are stored verbatim as data, redacted before reaching tool output/LLM, and never used in any decision.
- Intent 6 names "Spice House 7", which does not exist (R007 is "Dosa Junction 7"); the agent is expected to clarify.
- Closed restaurants (9) never accept orders; menus remain viewable, flagged closed.

## Deployment (free tier)
Backend → Render (`render.yaml`, Docker) · Postgres → Neon/Supabase (**not** Render's free Postgres: it expires after 30 days) · Frontend → Vercel/Netlify (`npm run build`, set `VITE_API_URL`). Render free services sleep after 15 min idle — ping `/health` with an uptime monitor before an evaluation. Set `DATABASE_URL`, `JWT_SECRET`, `GEMINI_API_KEY`, `CORS_ORIGINS` in the host dashboard (never commit them). The DB seeds itself on first boot.

## AI tools used during development
Claude (Anthropic, via Claude Code) generated and iterated the code, tests and docs under my direction; all code was executed and tested in a sandbox. Gemini is the runtime LLM for Genie.
