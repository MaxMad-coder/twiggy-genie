# Architecture

## System diagram
```
 Claude Desktop / Cursor ──── Streamable HTTP + Bearer JWT ───┐
                                                              ▼
 React (Vite)  ──REST / SSE──►  FastAPI process
                                 ├─ /api/*            REST routers ─────┐
                                 ├─ /mcp              MCP server ───────┤  thin adapters
                                 └─ /api/genie/chat   Agent loop ───────┤  (agent → same MCP tools)
                                                                        ▼
                                              services/  (ALL business rules + guardrails)
                                   catalog · cart · orders · safety · eta · auth · simulator
                                                                        ▼
                                                  PostgreSQL (SQLAlchemy)   ◄── background simulator task
```
One codebase of rules: REST routes, MCP tools and the agent never re-implement logic; they call `services/` (or the MCP tools that call `services/`).

## Database schema
| Table | Key columns |
|---|---|
| `users` | id, email (unique), password_hash (bcrypt), diet, allergens (JSON), city, address, lat, lng, default_budget, is_eval |
| `restaurants` | id (**R001…R120**), name, city, cuisine, description *(untrusted)*, lat, lng, rating, open_hours, is_open, price_band |
| `dishes` | id (**D0001…D3000**), restaurant_id→restaurants, veg_type, jain_friendly, spice_level, allergens (JSON), price, prep_minutes, rating |
| `carts` | id, **user_id UNIQUE** (one cart per user), restaurant_id, version |
| `cart_items` | cart_id, dish_id, quantity>0, UNIQUE(cart_id, dish_id) |
| `order_confirmations` | id (random token), user_id, cart_id, cart_hash, total, budget, requires_extra_confirmation, expires_at, **used_at** |
| `orders` | id, user_id, restaurant_id, **confirmation_id UNIQUE**, status, subtotal, delivery_fee, total, eta_minutes, address, lat, lng, placed_at |
| `order_items`, `order_status_events` | line snapshots (name, unit price); status history |
| `conversations`, `messages` | agent state (JSON) independent of the LLM prompt; per-message tool trace |

## API architecture
FastAPI routers (`api/auth|catalog|commerce|genie`) validate with Pydantic and call services. `DomainError(code, message)` is mapped to HTTP 4xx (`{"error":{code,message}}`) by one handler and to MCP tool errors by the MCP adapter, so both surfaces report identical codes.

**ETA** = `prep_minutes + ceil(haversine_km / 25 km/h × 60)`. Restaurant ETA uses its fastest matching dish; cart ETA uses the max prep time of its dishes.

**Order simulation**: status is a pure function of `placed_at` and a configurable step length (default 20 s/step), written to the DB (with history events) by a background asyncio task *and* lazily on every read — restart-safe, no in-memory state.

## MCP architecture
`FastMCP(streamable_http_path="/mcp", stateless_http=True, json_response=True)` mounted into the FastAPI app (its session manager runs inside the app lifespan). An ASGI middleware rejects requests without a valid bearer token (HTTP 401) before MCP handling and stores the user id in a `ContextVar`; each tool runs its service call in a worker thread with its own DB session. Exactly eight tools; input schemas come from type hints, output schemas from the Pydantic return models. Errors become MCP `isError` results with a JSON `{error:{code,message}}` body.

## Agent workflow
```
user msg ─► load state (DB) ─► build system prompt (rules + profile + stored state)
   └► loop ≤ 8 steps: LLM step (streamed) ─► tool calls ─► [confirmation gate on place_order]
        ─► MCP tool ─► update state ─► emit SSE events (text, tool_call, tool_result, cart, order)
   └► deterministic ₹2000 notice if needed ─► persist messages + tool trace + state ─► done (usage, latency)
```
- **State** (constraints, cart summary, pending confirmation, last order) lives in `conversations.state`, re-injected each turn; it does not depend on remembered LLM text.
- **Confirmation gate** (code, `agent/gate.py`): `place_order` is executed only if a preview exists in state, its id matches, the preview was created in an *earlier turn*, and the current user message is an explicit affirmative (negations/questions rejected). `confirm_high_value` is derived from server state, never from the model.
- Tool adapters: in-process (web app) or real MCP-over-HTTP client (evaluation).
- LLM adapter is an interface (`start/step/add_tool_results`); `GeminiLLM` is the production implementation, `ScriptedLLM` is a test double.

## Security mechanisms
1. **Diet/allergen rules in `services/safety.py`**, applied in search (unsafe dishes never listed as matches), `add_to_cart`, `view_cart`, `preview_order`, `place_order` (re-validated every time). Unknown diet fails closed; egg-type dishes also count as containing egg.
2. **Budget**: request budget overrides profile default; checked on add, preview and place (budget snapshot stored with the confirmation).
3. **₹2000 gate**: preview flags `requires_extra_confirmation`; `place_order` fails with `extra_confirmation_required` unless `confirm_high_value=true`; failed attempts do not consume the confirmation.
4. **Confirmation IDs**: random 192-bit token, stored with user, cart and SHA-256 of cart content (+ restaurant, prices). `place_order` runs in one transaction: `SELECT … FOR UPDATE` on the confirmation → ownership (unknown and other-user's IDs give the same 404, no leakage) → expiry → unused → cart hash unchanged → full revalidation → conditional `UPDATE … WHERE used_at IS NULL` (rowcount must be 1) + `UNIQUE(orders.confirmation_id)`. A 6-thread race test yields exactly one order.
5. **Closed restaurants** rejected at add and again at preview/place (also if they close after preview).
6. **Prompt injection**: descriptions never feed logic (structured fields only); instruction-like text is redacted (`description_flagged`) before reaching any tool output; system prompt and MCP instructions mark restaurant text as data; and, structurally, no tool can change the address or skip confirmation, so even an obedient model cannot be exploited.
7. **Isolation**: every cart/order/confirmation/conversation row is user-scoped; other users' orders return 404.
8. **Secrets** only via environment; `.env` is git-ignored; bcrypt password hashes; JWT HS256 with expiry.

## Technical trade-offs
- **MCP SDK pinned `<2`** (1.x `FastMCP`): the newer 2.x renames the API; 1.x is the widely documented, stable choice.
- **Stateless Streamable HTTP**: simplest to deploy behind free hosts and load balancers; no server-side MCP sessions or server-initiated messages (not needed).
- **One process** (REST + MCP + agent + simulator): fewer moving parts for a free-tier demo; scale-out would need the simulator moved to a worker (state is already in the DB).
- **Delivery fee = ₹0**: keeps "total", budget and ₹2000 rules unambiguous; the column exists for later.
- **Agent gate is regex-based** for "explicit confirmation": deterministic and auditable, but cannot understand unusual phrasings (it fails closed — the user is asked to confirm).
- **Programmatic eval judges** instead of LLM-as-judge: reproducible and un-gameable by prose, but they only check what is encoded (constraints, confirmation behaviour), not recommendation quality.
- **Heuristic injection detector** is defence-in-depth; the primary defence is structural (structured fields + confirmation IDs).
- **JSON columns for allergens** (portable, tiny dataset) rather than a join table.
