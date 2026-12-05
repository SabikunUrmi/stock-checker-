# PharmaStock AI

AI-powered pharmacy inventory and operations SaaS for independent pharmacies and chains (target market: Bangladesh, built to expand).
Batch-level stock, expiry management, suppliers and purchase orders, POS sales, deterministic restocking, analytics, a Gemini-powered
assistant that answers from your real data, a RAG knowledge assistant, and an MCP server.

**Stack:** Python 3.12 · FastAPI · Pydantic v2 · async SQLAlchemy · PostgreSQL + pgvector · Alembic · uv · Gemini (chat/tool calling) ·
EmbeddingGemma via Hugging Face (embeddings) · official MCP SDK · React + TypeScript + Tailwind + Radix · Docker · Render.

## What is verified (and what is not)
| Area | Status |
|---|---|
| Backend: 133 automated tests against real PostgreSQL 16 + pgvector (auth, tenant isolation, roles, stock ledger, FEFO, expiry, POs, sales, concurrency, restocking maths, analytics, AI tools, RAG, MCP over HTTP + in-memory) | Passing |
| Migrations: up / down / up, `alembic check` shows no drift; schema built only by Alembic | Verified |
| Frontend: strict TypeScript, production build, 13 UI tests (Vitest + Testing Library) driving the real app against the live API | Passing |
| MCP: official client over HTTP (`/mcp`) and stdio against a seeded server | Verified |
| **Gemini and EmbeddingGemma live calls** | **Not run** (no API keys / network in the build sandbox). Both are behind interfaces and tested with deterministic fakes; Gemini request/response conversion is unit-tested offline. Verify with your keys. |
| **Docker image / compose / Render blueprint** | **Written but not built** (no Docker in the build sandbox). |
| Visual check in a real browser | Not done; UI verified through DOM tests, types and build only. |

## Quick start (local)
```bash
cp .env.example .env              # set DATABASE_URL and JWT_SECRET_KEY (>=32 chars)
uv sync
uv run alembic upgrade head
uv run python -m scripts.seed --reset      # demo data: 3 branches, 34 medicines, ~1,100 sales, POs in every state
uv run uvicorn app.main:app --reload       # API + MCP on :8000
cd frontend && npm ci && npm run dev       # UI on :5173 (proxies /api to :8000)
```
Demo logins (password `Demo@12345678`): `owner@shapla-pharmacy.example`, `manager@shapla-pharmacy.example` (Dhanmondi, Uttara),
`staff@shapla-pharmacy.example` (Dhanmondi). Demo data is synthetic. Brand names are only realistic labels.

The app **refuses to start** if `DATABASE_URL` or `JWT_SECRET_KEY` is missing or weak. AI features are optional: without `GEMINI_API_KEY`
the assistant returns a clear 503; without `HF_TOKEN` document upload/search does the same; everything else works.

### Docker
```bash
cp .env.example .env     # set POSTGRES_PASSWORD, JWT_SECRET_KEY (+ GEMINI_API_KEY, HF_TOKEN)
docker compose up --build            # http://localhost:8000 (UI), /docs (API), /mcp
docker compose exec app python -m scripts.seed
```
### Render
Push the repo, create a Blueprint from `render.yaml`, then set `GEMINI_API_KEY` and `HF_TOKEN` in the dashboard. Migrations run on start.
`postgres://` / `postgresql://` URLs from Render are converted to the asyncpg driver automatically.

## Architecture
Every business module under `app/modules/<name>/` has `controllers.py` (HTTP only), `services.py` (business rules + authorization),
`repositories.py` (queries), `schemas.py`, `models.py`, `dependencies.py`. All REST routes are under `/api/v1`.
`app/services_container.py` wires services once; REST, the AI agent and MCP all call the same services, so no logic is duplicated.

* **Tenancy and authorization.** Each request builds a `RequestContext` (user, organization, role, accessible branches). Every repository
  query is scoped by `organization_id`; branch access is checked in services (`ensure_branch`): another tenant's IDs return 404,
  an unauthorised branch inside your org returns 403. Roles: owner (everything), manager (stock, purchasing, reports in assigned branches),
  staff (sell and view). A user belongs to one organization in this MVP.
* **Auth.** Argon2 passwords, short-lived JWTs, logout bumps `users.token_version` which invalidates all earlier tokens (also for MCP).
* **Stock integrity.** `MedicineBatch.current_quantity` changes only through `InventoryService.record_movement`, which writes the
  append-only `inventory_transactions` ledger row in the same transaction; rows are locked `FOR UPDATE`; DB `CHECK` constraints forbid negative
  stock. Receiving a PO, sales, returns and transfers are atomic (a concurrency test proves no overselling).
* **Expiry.** Expired batches are excluded from saleable stock, FEFO allocation, valuation and restocking. Nothing is removed automatically;
  removal and supplier returns are explicit, audited actions.
* **Restocking.** Deterministic maths in `restocking/services.py::compute_recommendation`: average daily sales over the observation window,
  days of stock left, safety stock, reorder point (lead time from the supplier), target level, pending PO quantity, urgency, estimated cost.
  Each recommendation returns its calculation. Histories under 14 days are flagged low confidence. No seasonal forecasting is claimed.
* **Money.** `NUMERIC(14,2)` and `Decimal` everywhere, rounded half-up; discounts are apportioned exactly and refunds never drift.
* **AI agent.** `ai_agent/tools.py` defines 9 Pydantic-validated tools (the 8 required plus `search_knowledge_base`). The model chooses tools;
  each runs inside a SAVEPOINT with the caller's context; errors become tool results the model must report. No SQL, no writes. A bounded loop
  (6 steps) persists conversations/messages. The system prompt forbids invented figures and medical advice.
* **RAG.** Upload (PDF/DOCX/TXT/MD, 10 MB) → extract → paragraph-aware chunks → EmbeddingGemma vectors (768-d) → pgvector.
  Retrieval is an exact cosine search always filtered by organization, with a relevance threshold; answers cite sources; a medical-question
  guard refuses dosage/prescription/treatment questions before any model call; "nothing found" is stated explicitly.
* **MCP.** `/mcp` (streamable HTTP, bearer JWT, stateless so identities can never leak between requests) and stdio. Tools:
  `get_inventory_summary`, `get_expiring_batches`, `get_low_stock_medicines`, `get_sales_summary`, `get_restock_recommendations`;
  resource `pharmacy://inventory/policies` (rendered with your org's settings); prompt `inventory_analysis`. Context is rebuilt on every call.

### MCP examples
```bash
uv run python examples/mcp_client_http.py http://localhost:8000 owner@shapla-pharmacy.example Demo@12345678
MCP_USER_EMAIL=owner@shapla-pharmacy.example uv run python examples/mcp_client_stdio.py
```
For Claude Desktop (stdio): command `uv`, args `["run","--directory","/path/to/pharmastock-ai","python","-m","app.mcp_server.stdio"]`,
env `DATABASE_URL`, `JWT_SECRET_KEY`, `MCP_USER_EMAIL`. stdio acts as that single user, so run it only on a trusted machine.

## Tests
```bash
createdb pharmastock_test && psql pharmastock_test -c "CREATE EXTENSION vector"   # needs pgvector
TEST_DATABASE_URL=postgresql+asyncpg://user:pass@localhost/pharmastock_test uv run pytest
cd frontend && npm run typecheck && API_BASE=http://localhost:8000 npm test      # UI tests need the API running (seeded or empty DB)
```

## Known limitations / next steps
* One organization per user; staff are created by the owner (no email invitations or password reset yet).
* Notifications are generated on demand (Refresh) rather than by a scheduler.
* Single currency/timezone per organization; no accounting, tax or barcode-scanner integration.
* Vector search is exact (100% recall per tenant). Add an HNSW index and `hnsw.iterative_scan` if one tenant exceeds ~100k chunks.
* The frontend ships as one ~260 kB (gzip) bundle; route-level code splitting is a straightforward follow-up.
* Dev tooling (Vite 5) has known advisories in `npm audit` that affect the dev server only, not the production build.
* Rate limiting and an upload virus scan are not implemented; put the app behind a gateway for public exposure.
