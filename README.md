<div align="center">
  <img src="assests/Chibi%20Beelzebub%20Sticker%20Logo.png" alt="Beelzebub Logo" width="320" />
  <h1>Beelzebub — Private AI Business Operations Agent</h1>
  <p>
    <strong>Local-first AI operations command center for small retail and distribution businesses</strong><br />
    Deterministic business math · Multi-tenant PostgreSQL truth · LangGraph + Local Ollama (<code>qwen2.5:1.5b</code>) · Human-approved execution
  </p>
  <p>
    <strong>Live Frontend:</strong>
    <a href="https://beelzebub-ai-business-operations-agent.pages.dev" target="_blank" rel="noopener noreferrer">
      https://beelzebub-ai-business-operations-agent.pages.dev
    </a>
    · <strong>License:</strong> <a href="LICENSE">Apache-2.0</a>
  </p>
</div>

---

## Why Beelzebub?

Small retail and distribution businesses run on thin margins and messy spreadsheets—yet sending private supplier pricing, purchasing budgets, stock levels, and customer invoices to external cloud LLM APIs creates serious privacy and arithmetic risks.

**Beelzebub solves both:**
- **100% Private Local AI:** Uses local **Ollama** (defaulting to **`qwen2.5:1.5b`**, ~1 GB RAM, with live switching to `qwen3:1.7b`, `qwen2.5-coder:1.5b`, etc.) so sensitive business data never leaves your machine.
- **Zero-Hallucination Math:** The LLM only handles natural-language intent and plain-English briefings. Deterministic Python (`Decimal`) services calculate every stock balance, 30-day sales velocity, MOQ, pack-size multiple, tax line, and budget limit.
- **Human-in-the-Loop Execution:** Purchase orders are created as version- and SHA-256 hash-pinned drafts (`PENDING_APPROVAL`) and execute only after an authorized `OWNER`, `ADMIN`, or `MANAGER` approves them.
- **Hybrid Proactive Purchasing:** Whether you ask the agent in natural language or save a new supplier quotation on an at-risk SKU, Beelzebub helps turn real stock gaps into budget-safe draft purchase orders in one click.

---

## System Architecture & Live Hybrid Deployment

Beelzebub separates the **public static web UI** (deployed at [beelzebub-ai-business-operations-agent.pages.dev](https://beelzebub-ai-business-operations-agent.pages.dev)) from the **private local backend & AI engine**:

```text
Browser (Cloudflare Pages: https://beelzebub-ai-business-operations-agent.pages.dev)
   │
   ▼  HTTPS (Tailscale Funnel: https://<machine>.<tailnet>.ts.net)
FastAPI Backend (Local Laptop · 127.0.0.1:8000)
   ├── Auth & Tenant Isolation ──► JWT + Composite Business FKs
   ├── LangGraph Orchestrator  ──► Local Ollama (qwen2.5:1.5b) + PostgresSaver Checkpoints
   ├── Deterministic Services  ──► Inventory Velocity, Supplier Ranking, Budget Optimizer, Invoices
   └── PostgreSQL 16 (Docker)  ──► 20 Tables + Append-Only Movements + Immutable Audit Logs
```

---

## How Every Page Works

Once signed in, every screen shares a live **5-card KPI header** (**Low / At-Risk SKUs**, **Active Suppliers**, **Pending Approvals**, **Overdue Receivables**, and an inline-editable **Purchasing Budget**) plus a multi-business workspace switcher and team management modal.

### 1. Sign In & Business Onboarding
- Supports both **Sign In** and **Create Account + Business** (setting business name, currency such as `AED`, `USD`, `EUR`, or `INR`, and optional starting **Purchasing Budget**).
- Includes show/hide password toggle and one-click **Demo Account** quick-fill buttons (`Owner`, `Manager`, `Staff`) for `Gulf Spark Electronics LLC`.

![Sign In and Business Onboarding](docs/screenshots/01-login.png)

### 2. Command (LangGraph AI Operations Orchestrator)
- **Live SSE Streaming & Multi-Turn Memory:** Streams each LangGraph node step (`extract_intent` → `gather_business_context` → `build_recommendation_plan` → `verify_policy_and_math` → `stream_briefing`) backed by PostgreSQL thread checkpoints (`PostgresSaver`), so follow-ups like excluding a supplier remember prior context.
- **Saved Budget Awareness:** Uses your company's saved **Purchasing Budget** automatically when you ask for reorder help without specifying an amount, or lets a typed budget in chat override it for that run.
- **Bounded Policy Verifier Loop:** Checks budget limits, MOQs, and pack sizes; if urgent items were dropped under a tight budget, it automatically retries with cost-optimized supplier selection.
- **Plain-English Briefings & Cards:** Conversational queries (like *"What should I do now?"*) return clear operational next steps naming products (`Name (SKU)`), missing-supplier alerts, demand warnings, proposed PO breakdowns, and excluded items.

![Command — LangGraph AI Operations Orchestrator](docs/screenshots/02-command.png)

### 3. Inventory & Suppliers
- **30-Day Sales Demand Forecasting:** Computes average daily sales (`STOCK_SOLD` over 30 days) and **Days Left** (`available / daily_sales`), automatically flagging `OUT_OF_STOCK`, `LOW_STOCK`, and `LEAD_TIME_RISK` (when days of stock left are fewer than the fastest supplier lead time).
- **Full Catalog Management:** Add/edit **Products** (with inline **+ New category** creation so new businesses can define categories on the fly), add **Suppliers**, and create/update **Supplier Offers** (unit price, MOQ, pack size, lead time, availability).
- **Proactive 1-Click `Generate Draft PO`:** When inspecting any at-risk SKU (`OUT_OF_STOCK`, `LOW_STOCK`, or `LEAD_TIME_RISK`), eligible **Supplier Offers** immediately provide a 1-click **`Generate Draft PO`** button that respects MOQ, pack size, and your saved **Purchasing Budget** and queues the PO straight into **Approvals & POs**.
- **Append-Only Stock Ledger:** Record `STOCK_RECEIVED`, `STOCK_SOLD`, `STOCK_RESERVED`, `STOCK_RELEASED`, or `STOCK_ADJUSTMENT` movements with row-level database locking (`SELECT ... FOR UPDATE`).

![Inventory and Suppliers](docs/screenshots/03-inventory-suppliers.png)

### 4. Approvals & POs
- **Role-Based Sign-Off:** `OWNER`, `ADMIN`, and `MANAGER` can approve or reject pending purchase orders; `STAFF` is blocked (`403` / rule enforcement).
- **SHA-256 Version & Tamper Protection:** Each `ApprovalRequest` locks onto an exact PO `version` and canonical `content_hash`. Editing quantities on a PO bumps `version`, marks stale pending approvals `INVALIDATED`, and sets the PO to `REQUIRES_REVIEW` until re-submitted.
- **Controlled Stock Execution:** Clicking **`Execute & Receive Stock`** transitions an approved PO to `RECORDED` and writes `STOCK_RECEIVED` movements directly into warehouse balances.

![Approvals and Purchase Orders](docs/screenshots/04-approvals-pos.png)

### 5. Invoices
- Create **Customers** and **Customer Invoices**, filter **All** vs. **Overdue** invoices (computed in each business's timezone), and record partial or full payments while blocking overpayments or cancelled-invoice payments.

![Invoices and Receivables Monitoring](docs/screenshots/05-invoices.png)

### 6. Audit History
- Displays every **LangGraph Workflow** trace (status, thread ID, step events) alongside the immutable **Audit Log** timeline recording `USER` and `AGENT` mutations across inventory, budgets, POs, approvals, and team changes.

![Audit History and Agent Workflows](docs/screenshots/06-audit-history.png)

---

## Technology Stack

| Layer | Technology |
|---|---|
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, `motion/react`, React Bits (`DotField`, `Aurora`, `BlurText`, `CountUp`, `SpecularButton`) |
| **Backend API** | Python 3.12, FastAPI, Pydantic v2, PyJWT, Argon2 (`pwdlib`) |
| **AI & Orchestration** | LangGraph (`StateGraph`), `langgraph-checkpoint-postgres`, `langchain-ollama` (`qwen2.5:1.5b` default) |
| **Database** | PostgreSQL 16 (Docker, port `55432`), SQLAlchemy 2.x, Alembic (composite multi-tenant FKs) |
| **Testing** | Pytest (47 automated schema, service, API, and workflow tests) & `oxlint` |

---

## How to Run Locally

### Prerequisites
- **Python 3.12+**
- **Node.js 20+** and **npm**
- **Docker Desktop**
- **Ollama** installed locally with a small 1.5B–1.7B model pulled:
  ```powershell
  ollama pull qwen2.5:1.5b
  ```
  *(Optional additional models detected automatically in the UI dropdown: `qwen3:1.7b`, `qwen2.5-coder:1.5b`.)*

### 1. Configure `.env`
```powershell
Copy-Item .env.example .env
```
Edit `.env` to set:
- `POSTGRES_PASSWORD` and matching password in `DATABASE_URL` (port **`55432`**).
- `SECRET_KEY` — generate a secure random key:
  ```powershell
  .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
- `LLM_MODEL=qwen2.5:1.5b` (default).

### 2. Start PostgreSQL & Apply Alembic Migrations
```powershell
docker compose up -d
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
```

### 3. Seed Demo Data (Optional)
Seeds **Gulf Spark Electronics LLC** (8 SKUs, 30-day sales history, 4 suppliers, overdue/paid invoices, and 3 demo role accounts):
```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m app.db.seed
Pop-Location
```

### 4. Start the Backend (Terminal 1)
Ensure Ollama is running (`http://localhost:11434`), then start FastAPI:
```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
Pop-Location
```
API docs are available locally at `http://127.0.0.1:8000/docs`.

### 5. Start the Frontend (Terminal 2)
```powershell
Push-Location frontend
npm install
npm run dev
```
Open **`http://localhost:5173`**.

---

## Hybrid Cloud Deployment (Cloudflare Pages + Tailscale Funnel)

Because PostgreSQL and Ollama run privately on your machine, you can deploy the static frontend globally on **Cloudflare Pages** (free tier, commercial-friendly, unlimited static bandwidth) and expose your local FastAPI server over a permanent HTTPS URL via **Tailscale Funnel**:

1. **Expose Local Backend via Tailscale Funnel (Admin PowerShell):**
   - Enable **MagicDNS**, **HTTPS**, and **Funnel** in the Tailscale Admin Console.
   - Start Funnel persistently on port `8000`:
     ```powershell
     tailscale funnel --bg 8000
     tailscale funnel status
     ```
   - This gives a permanent URL such as `https://<your-machine>.<your-tailnet>.ts.net` (pause anytime with `tailscale funnel --https=443 off`, or switch to `tailscale serve --bg 8000` for private-tailnet-only access).

2. **Deploy Frontend to Cloudflare Pages:**
   - Connect your GitHub repository under **Workers & Pages → Create → Pages**.
   - **Root directory:** `frontend`
   - **Build command:** `npm run build`
   - **Build output directory:** `dist`
   - **Environment variable:** `VITE_API_BASE` = `https://<your-machine>.<your-tailnet>.ts.net`

3. **Allow Your Deployed Frontend in `.env`:**
   Update `CORS_ORIGINS` in `.env` (no trailing `/`) and restart `uvicorn`:
   ```env
   CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,https://beelzebub-ai-business-operations-agent.pages.dev
   ```

> **Live Deployment Note:** The web UI is hosted at [https://beelzebub-ai-business-operations-agent.pages.dev](https://beelzebub-ai-business-operations-agent.pages.dev) and connects to the host machine's local FastAPI, PostgreSQL 16, and Ollama backend when the host machine and Tailscale Funnel are online.

---

## Inspecting PostgreSQL Visually (DBeaver / CLI)

Connect with **DBeaver**, **pgAdmin**, or VS Code using:
- **Host:** `127.0.0.1` · **Port:** `55432` · **Database:** `beelzebub` · **User:** `beelzebub` · **Password:** `POSTGRES_PASSWORD` from `.env`

Or open `psql` directly inside Docker:
```powershell
docker exec -it beelzebub-db psql -U beelzebub -d beelzebub
```

---

## Demo Accounts (`Gulf Spark Electronics LLC`)

Password for all demo accounts: `DemoPass123!`

| Role | Email | Capabilities |
|---|---|---|
| **Owner** | `owner@gulfspark.ae` | Full workspace control, budget updates, AI workflows, PO approvals & stock execution |
| **Manager** | `manager@gulfspark.ae` | AI workflows, inventory/offers/invoices, PO approvals |
| **Staff** | `staff@gulfspark.ae` | Stock movements & draft POs; blocked from approvals and budget edits (RBAC enforced) |

---

## Running Verification Tests

```powershell
# Backend schema, multi-tenant isolation, services, API & LangGraph tests (47 tests)
.\.venv\Scripts\python.exe -m pytest backend\tests -v

# Frontend TypeScript check, Vite build & oxlint
Push-Location frontend
npm run build
npm run lint
Pop-Location
```

---

## Project Structure

```text
Beelzebub-AI-Business-Operations-Agent/
├── assests/                 # Transparent brand logo assets
├── backend/
│   ├── app/
│   │   ├── api/             # FastAPI routers & JWT/tenant dependencies
│   │   ├── core/            # Settings & Argon2/JWT security
│   │   ├── db/              # SQLAlchemy base, session & idempotent seed
│   │   ├── models/          # 20 multi-tenant SQLAlchemy models
│   │   ├── schemas/         # Pydantic request/response contracts
│   │   ├── services/        # Deterministic inventory, supplier, PO, approval & invoice logic
│   │   ├── tools/           # Validated agent tools wrapping services
│   │   └── workflows/       # LangGraph orchestrator, SSE streaming & local Ollama integration
│   ├── migrations/          # Alembic database migrations (head: c4a91f7e2d01)
│   └── tests/               # Pytest suite (47 tests)
├── docs/                    # Architecture, design docs & UI screenshots (`docs/screenshots/`)
├── frontend/                # React 19 + Vite + TypeScript + Tailwind v4 + React Bits UI
├── docker-compose.yml       # PostgreSQL 16 container (port 55432)
├── LICENSE                  # Apache License 2.0
└── .env.example             # Environment configuration template
```

---

## License

This project is licensed under the **Apache License 2.0** — see the [LICENSE](LICENSE) file for details.
