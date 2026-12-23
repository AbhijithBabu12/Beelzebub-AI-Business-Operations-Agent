<div align="center">
  <img src="assests/Chibi%20Beelzebub%20Sticker%20Logo.png" alt="Beelzebub Logo" width="320" />
  <h1>Beelzebub — Private AI Business Operations Agent</h1>
  <p>
    <strong>Local-first AI operations command center for small retail and distribution businesses</strong><br />
    Deterministic business math · Multi-tenant PostgreSQL truth · LangGraph + Local Ollama · Human-approved execution
  </p>
</div>

---

## Why Beelzebub?

Small retail and distribution businesses run on thin margins and messy spreadsheets—yet sending private supplier pricing, stock levels, and customer invoices to external cloud LLM APIs creates serious privacy and accuracy risks.

**Beelzebub solves both:**
- **100% Private Local AI:** Runs against local **Ollama** (`qwen2.5-coder:1.5b`, fitting comfortably on an 8 GB RAM laptop) with zero business data leaving your machine.
- **Zero-Hallucination Math:** The LLM never computes totals, taxes, or stock balances. Deterministic Python (`Decimal`) services calculate every quantity, MOQ, pack size, VAT line, and budget limit.
- **Human-in-the-Loop Safety:** Consequential actions—like purchase orders—are created as version- and SHA-256 hash-pinned drafts (`PENDING_APPROVAL`) and execute only after an authorized `MANAGER` or `OWNER` signs off.

---

## What the Platform Can Do

1. **AI Operations Orchestrator (`AI Command`):**
   - Understands natural-language business requests (e.g., *"I have AED 10,000 available for purchasing this month. Recommend what to reorder considering prices, MOQs, and lead times."*).
   - Runs a stateful **LangGraph** workflow (`extract_intent` → `gather_business_context` → `build_recommendation_plan` → `verify_policy_and_math` → `explain_and_prepare`).
   - Includes a **self-correcting policy verifier** that automatically retries with cost-optimized supplier selection if fast-delivery choices exhaust the budget before covering urgent items.
2. **Inventory & Supplier Intelligence (`Inventory & Suppliers`):**
   - Tracks on-hand, reserved, and available stock across warehouse locations via append-only `inventory_movements` and row-locked (`SELECT ... FOR UPDATE`) balance updates.
   - Compares active supplier offers per SKU (unit price, minimum order quantity, pack size rounding, lead time, and preferred supplier status).
3. **Human Approval Gate & PO Execution (`Approvals & POs`):**
   - Enforces role-based authorization (`OWNER`, `ADMIN`, `MANAGER` can approve/reject; `STAFF` cannot).
   - Pins each `ApprovalRequest` to an exact PO `version` and canonical SHA-256 `content_hash`—any modification after submission automatically invalidates stale approvals.
   - Executes approved POs into `RECORDED` status and receives ordered stock directly into warehouse balances.
4. **Invoice & Cash-Flow Monitoring (`Invoices`):**
   - Detects overdue customer invoices in the business's configured timezone (`Asia/Dubai`), computes outstanding balances dynamically from payment records, and blocks overpayments or payments on cancelled invoices.
5. **Traceable Workflow & Audit History (`Audit History`):**
   - Persists every LangGraph run (`workflows`, `workflow_events`) and consequential business mutation (`audit_logs`) with actor type (`USER`, `AGENT`, `SYSTEM`) and state snapshots.

---

## How We Built It

| Layer | Technology |
|---|---|
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, `motion/react`, React Bits (`DotField`, `Aurora`, `BlurText`, `CountUp`, `SpotlightCard`) |
| **Backend API** | FastAPI, Pydantic v2, PyJWT, Argon2 (`pwdlib`) |
| **Agent Orchestration** | LangGraph (`StateGraph`), `langchain-ollama` (`qwen2.5-coder:1.5b` via local Ollama) |
| **Database & Migrations** | PostgreSQL 16 (Docker), SQLAlchemy 2.x, Alembic (20 application tables with multi-tenant composite foreign keys) |
| **Testing** | Pytest (45 automated schema, service, API, and workflow tests) |

### Architecture Overview

```text
Business Owner (React UI)
   │
   ▼  JWT + Multi-Tenant Business Isolation (FastAPI)
LangGraph Agent Orchestrator (Local Ollama 1.5B)
   ├── Validated Tools ──► Deterministic Python Services (Decimal math + Row Locking)
   ├── Policy Verifier ──► Bounded Self-Correction Loop (Budget, MOQ, Pack Size)
   └── Approval Gate   ──► Version + SHA-256 Hash Lock in PostgreSQL 16
```

---

## How to Run Locally

### Prerequisites
- **Python 3.12+**
- **Node.js 20+** and **npm**
- **Docker Desktop** (for PostgreSQL 16)
- **Ollama** installed locally (`ollama pull qwen2.5-coder:1.5b`)

### 1. Configure Environment
Copy `.env.example` to `.env` and set your local passwords/secret:
```powershell
Copy-Item .env.example .env
```
Make sure `DATABASE_URL` uses port **`55432`** (matching `docker-compose.yml`) and `POSTGRES_PASSWORD` matches the password in `DATABASE_URL`.

### 2. Start PostgreSQL & Apply Migrations
```powershell
docker compose up -d
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
```

### 3. Seed Demo Electronics Distributor Data
Seeds **Gulf Spark Electronics LLC** (8 products, 4 suppliers, overdue/paid invoices, and 3 role-based demo users):
```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m app.db.seed
Pop-Location
```

### 4. Start the Backend (Terminal 1)
Ensure Ollama is running (`http://localhost:11434`), then start FastAPI:
```powershell
Push-Location backend
..\.venv\Scripts\uvicorn.exe app.main:app --reload
```
API docs will be available at `http://127.0.0.1:8000/docs`.

### 5. Start the Frontend (Terminal 2)
```powershell
Push-Location frontend
npm install
npm run dev
```
Open **`http://localhost:5173`**.

---

## Demo Accounts (`Gulf Spark Electronics LLC`)

All demo users share the password `DemoPass123!` (with one-click quick-fill buttons on the sign-in screen):

| Role | Email | Permissions |
|---|---|---|
| **Owner** | `owner@gulfspark.ae` | Full access: run AI workflows, approve/reject POs, execute POs & receive stock |
| **Manager** | `manager@gulfspark.ae` | Run AI workflows, manage inventory/invoices, approve/reject POs |
| **Staff** | `staff@gulfspark.ae` | Manage stock & draft POs; blocked from approving POs (RBAC enforced) |

---

## Running Tests

```powershell
# Backend schema, business services, API auth, and agent workflow tests
.\.venv\Scripts\python.exe -m pytest backend\tests -v

# Frontend typecheck, build, and lint
Push-Location frontend
npm run build
npm run lint
Pop-Location
```

---

## Project Structure

```text
Beelzebub-AI-Business-Operations-Agent/
├── assests/                 # Brand logo assets
├── backend/
│   ├── app/
│   │   ├── api/             # FastAPI routers & JWT/tenant dependencies
│   │   ├── core/            # Settings & Argon2/JWT security
│   │   ├── db/              # SQLAlchemy base, session & idempotent seed
│   │   ├── models/          # 20 multi-tenant SQLAlchemy models
│   │   ├── schemas/         # Pydantic request/response contracts
│   │   ├── services/        # Deterministic inventory, supplier, PO, approval & invoice logic
│   │   ├── tools/           # Validated agent tools wrapping services
│   │   └── workflows/       # LangGraph orchestrator & local Ollama integration
│   ├── migrations/          # Alembic database migrations
│   └── tests/               # Pytest suite (45 tests)
├── docs/                    # Product requirements, architecture, DB design & ADRs
├── frontend/                # React + Vite + TypeScript + Tailwind + React Bits UI
├── docker-compose.yml       # PostgreSQL 16 container (port 55432)
└── .env.example             # Environment configuration template
```
