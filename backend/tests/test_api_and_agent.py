from datetime import date
from decimal import Decimal
import json
import sys
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.models  # noqa: F401, E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.seed import DEMO_USER_PASSWORD, seed_demo_business  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    Business,
    InventoryLocation,
    User,
    Workflow,
    WorkflowEvent,
)


@pytest.fixture()
def api_context():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with TestingSessionLocal() as db:
        business_id = seed_demo_business(db)
        outsider = User(
            email="outsider@otherco.ae",
            full_name="Outsider User",
            hashed_password=hash_password("OutsiderPass123!"),
        )
        other_biz = Business(name="Other Co", currency_code="AED")
        db.add_all([outsider, other_biz])
        db.commit()

    def override_get_db():
        with TestingSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, TestingSessionLocal, business_id
    finally:
        app.dependency_overrides.clear()


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_auth_isolation(api_context) -> None:
    client, _session_factory, business_id = api_context

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@gulfspark.ae", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    owner_headers = _login(client, "owner@gulfspark.ae", DEMO_USER_PASSWORD)
    me = client.get("/api/v1/auth/me", headers=owner_headers)
    assert me.status_code == 200
    assert me.json()["businesses"][0]["role"] == "OWNER"

    outsider_headers = _login(client, "outsider@otherco.ae", "OutsiderPass123!")
    forbidden = client.get(
        f"/api/v1/businesses/{business_id}/inventory/low-stock",
        headers=outsider_headers,
    )
    assert forbidden.status_code == 403


def test_end_to_end_aed_10000_agent_approval_and_execution(api_context) -> None:
    client, session_factory, business_id = api_context
    owner_headers = _login(client, "owner@gulfspark.ae", DEMO_USER_PASSWORD)
    manager_headers = _login(client, "manager@gulfspark.ae", DEMO_USER_PASSWORD)
    staff_headers = _login(client, "staff@gulfspark.ae", DEMO_USER_PASSWORD)

    agent_resp = client.post(
        f"/api/v1/businesses/{business_id}/agent/run",
        headers=owner_headers,
        json={
            "message": (
                "I have AED 10,000 available for purchasing this month. "
                "Check my inventory and recommend which products I should reorder. "
                "Consider supplier prices, minimum order quantities and delivery times."
            ),
            "create_draft_pos": True,
            "use_llm": False,
        },
    )
    assert agent_resp.status_code == 200, agent_resp.text
    body = agent_resp.json()

    assert body["status"] == "WAITING_FOR_APPROVAL"
    assert body["intent"] == "reorder_recommendation"
    assert Decimal(body["budget_amount"]) == Decimal("10000")
    assert body["overdue_invoices_count"] == 2
    assert len(body["created_purchase_orders"]) >= 1
    assert len(body["approval_requests"]) == len(body["created_purchase_orders"])

    plan = body["recommendation_plan"]
    assert plan is not None
    assert Decimal(plan["total_allocated"]) <= Decimal("10000.0000")
    excluded_skus = {item["sku"] for item in plan["excluded_items"]}
    assert "GS-TB4-DOCK" in excluded_skus

    # Verify Workflow and WorkflowEvents were recorded
    with session_factory() as db:
        wf = db.scalar(select(Workflow).where(Workflow.id == uuid.UUID(body["workflow_id"])))
        assert wf is not None
        assert wf.status == "WAITING_FOR_APPROVAL"
        events = db.scalars(
            select(WorkflowEvent).where(WorkflowEvent.workflow_id == wf.id)
        ).all()
        assert len(events) >= 4
        location = db.scalar(
            select(InventoryLocation).where(InventoryLocation.business_id == business_id)
        )
        assert location is not None
        location_id = str(location.id)

    first_req = body["approval_requests"][0]
    first_po_id = first_req["purchase_order_id"]

    # STAFF cannot approve
    staff_decide = client.post(
        f"/api/v1/businesses/{business_id}/approvals/{first_req['id']}/decide",
        headers=staff_headers,
        json={"decision": "APPROVED"},
    )
    assert staff_decide.status_code == 400

    # MANAGER approves
    mgr_decide = client.post(
        f"/api/v1/businesses/{business_id}/approvals/{first_req['id']}/decide",
        headers=manager_headers,
        json={"decision": "APPROVED", "comments": "Approved for monthly restock."},
    )
    assert mgr_decide.status_code == 200, mgr_decide.text
    assert mgr_decide.json()["decision"] == "APPROVED"

    # OWNER executes approved PO and receives stock into warehouse
    exec_resp = client.post(
        f"/api/v1/businesses/{business_id}/purchase-orders/{first_po_id}/execute",
        headers=owner_headers,
        json={"location_id": location_id, "receive_stock": True},
    )
    assert exec_resp.status_code == 200, exec_resp.text
    assert exec_resp.json()["status"] == "RECORDED"

    # Approve and execute any remaining POs from the workflow and verify workflow completes
    for rem_req in body["approval_requests"][1:]:
        rem_decide = client.post(
            f"/api/v1/businesses/{business_id}/approvals/{rem_req['id']}/decide",
            headers=manager_headers,
            json={"decision": "APPROVED"},
        )
        assert rem_decide.status_code == 200, rem_decide.text
        rem_exec = client.post(
            f"/api/v1/businesses/{business_id}/purchase-orders/{rem_req['purchase_order_id']}/execute",
            headers=owner_headers,
            json={"location_id": location_id, "receive_stock": True},
        )
        assert rem_exec.status_code == 200, rem_exec.text

    with session_factory() as db:
        wf_after = db.scalar(
            select(Workflow).where(Workflow.id == uuid.UUID(body["workflow_id"]))
        )
        assert wf_after is not None
        assert wf_after.status == "COMPLETED"
        assert wf_after.current_step == "executed_and_received"
        assert wf_after.completed_at is not None

    # Verify frontend dashboard read endpoints return consistent state
    overview_resp = client.get(
        f"/api/v1/businesses/{business_id}/overview",
        headers=owner_headers,
    )
    assert overview_resp.status_code == 200
    assert overview_resp.json()["total_products"] == 8

    products_resp = client.get(
        f"/api/v1/businesses/{business_id}/inventory/products",
        headers=owner_headers,
    )
    assert products_resp.status_code == 200
    assert len(products_resp.json()) == 8

    suppliers_resp = client.get(
        f"/api/v1/businesses/{business_id}/suppliers",
        headers=owner_headers,
    )
    assert suppliers_resp.status_code == 200
    assert len(suppliers_resp.json()) == 4

    pos_resp = client.get(
        f"/api/v1/businesses/{business_id}/purchase-orders",
        headers=owner_headers,
    )
    assert pos_resp.status_code == 200
    assert any(po["status"] == "RECORDED" for po in pos_resp.json())

    workflows_resp = client.get(
        f"/api/v1/businesses/{business_id}/workflows",
        headers=owner_headers,
    )
    assert workflows_resp.status_code == 200
    assert len(workflows_resp.json()) >= 1

    audit_resp = client.get(
        f"/api/v1/businesses/{business_id}/audit-logs",
        headers=owner_headers,
    )
    assert audit_resp.status_code == 200
    assert len(audit_resp.json()) >= 1


def test_registration_business_creation_invites_and_catalog_crud(api_context) -> None:
    client, _session_factory, _seed_biz = api_context

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "founder@nova.ae",
            "password": "StrongPass123!",
            "full_name": "Layla Founder",
            "business_name": "Nova Tech Trading",
            "currency_code": "AED",
        },
    )
    assert reg.status_code == 201, reg.text
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    me = client.get("/api/v1/auth/me", headers=headers).json()
    biz_id = me["businesses"][0]["id"]

    # Create a second business with an explicit starting purchasing budget
    biz2 = client.post(
        "/api/v1/businesses",
        headers=headers,
        json={
            "name": "Nova Audio Branch",
            "currency_code": "AED",
            "purchasing_budget": "25000.00",
        },
    )
    assert biz2.status_code == 201, biz2.text
    assert Decimal(biz2.json()["purchasing_budget"]) == Decimal("25000")

    # Update purchasing budget on main business and verify STAFF is blocked
    budget_update = client.patch(
        f"/api/v1/businesses/{biz_id}/budget",
        headers=headers,
        json={"purchasing_budget": "15000.00"},
    )
    assert budget_update.status_code == 200, budget_update.text
    assert Decimal(budget_update.json()["purchasing_budget"]) == Decimal("15000")

    # Invite a new manager and a staff member
    invite = client.post(
        f"/api/v1/businesses/{biz_id}/members",
        headers=headers,
        json={
            "email": "ops@nova.ae",
            "full_name": "Omar Ops",
            "role": "MANAGER",
            "password": "MemberPass123!",
        },
    )
    assert invite.status_code == 201, invite.text

    staff_invite = client.post(
        f"/api/v1/businesses/{biz_id}/members",
        headers=headers,
        json={
            "email": "clerk@nova.ae",
            "full_name": "Sara Clerk",
            "role": "STAFF",
            "password": "StaffPass123!",
        },
    )
    assert staff_invite.status_code == 201, staff_invite.text
    staff_login = client.post(
        "/api/v1/auth/login",
        json={"email": "clerk@nova.ae", "password": "StaffPass123!"},
    )
    staff_headers = {"Authorization": f"Bearer {staff_login.json()['access_token']}"}
    staff_budget = client.patch(
        f"/api/v1/businesses/{biz_id}/budget",
        headers=staff_headers,
        json={"purchasing_budget": "500.00"},
    )
    assert staff_budget.status_code == 403

    # Create category, product, supplier, supplier offer, customer, and invoice
    cat = client.post(
        f"/api/v1/businesses/{biz_id}/categories",
        headers=headers,
        json={"name": "Smart Cables"},
    )
    assert cat.status_code == 201, cat.text

    prod = client.post(
        f"/api/v1/businesses/{biz_id}/products",
        headers=headers,
        json={
            "sku": "NV-USB-01",
            "name": "Nova Braided Cable",
            "category_id": cat.json()["id"],
            "unit_cost": "10.00",
            "selling_price": "25.00",
            "reorder_point": "20",
            "target_stock_quantity": "100",
            "initial_stock": "5",
        },
    )
    assert prod.status_code == 201, prod.text
    prod_id = prod.json()["product_id"]

    patched_prod = client.patch(
        f"/api/v1/businesses/{biz_id}/products/{prod_id}",
        headers=headers,
        json={"reorder_point": "25", "target_stock_quantity": "120"},
    )
    assert patched_prod.status_code == 200
    assert Decimal(patched_prod.json()["reorder_point"]) == Decimal("25.000")

    sup = client.post(
        f"/api/v1/businesses/{biz_id}/suppliers",
        headers=headers,
        json={"name": "Al Quoz Distributors"},
    )
    assert sup.status_code == 201, sup.text

    offer = client.post(
        f"/api/v1/businesses/{biz_id}/supplier-products",
        headers=headers,
        json={
            "supplier_id": sup.json()["id"],
            "product_id": prod_id,
            "unit_price": "9.50",
            "minimum_order_quantity": "10",
            "pack_size": "5",
            "lead_time_days": 2,
        },
    )
    assert offer.status_code == 201, offer.text

    # Proactive 1-click quick Draft PO from the saved supplier offer (fits saved 15,000 budget)
    quick_po = client.post(
        f"/api/v1/businesses/{biz_id}/products/{prod_id}/quick-po",
        headers=headers,
        json={"supplier_id": sup.json()["id"]},
    )
    assert quick_po.status_code == 200, quick_po.text
    assert quick_po.json()["purchase_order"]["status"] == "PENDING_APPROVAL"
    assert quick_po.json()["approval_request"]["status"] == "PENDING"

    cust = client.post(
        f"/api/v1/businesses/{biz_id}/customers",
        headers=headers,
        json={"customer_code": "NV-C-1", "name": "Marina Mobile"},
    )
    assert cust.status_code == 201, cust.text

    inv = client.post(
        f"/api/v1/businesses/{biz_id}/invoices",
        headers=headers,
        json={
            "customer_id": cust.json()["id"],
            "invoice_number": "INV-NV-001",
            "invoice_date": str(date.today()),
            "due_date": str(date.today()),
            "total_amount": "500.00",
        },
    )
    assert inv.status_code == 201, inv.text

    # Reorder prompt with NO numeric budget should automatically apply saved 15000.00 budget
    saved_budget_run = client.post(
        f"/api/v1/businesses/{biz_id}/agent/run",
        headers=headers,
        json={
            "message": "Check inventory and recommend what to reorder within our saved purchasing budget.",
            "create_draft_pos": True,
            "use_llm": False,
        },
    )
    assert saved_budget_run.status_code == 200, saved_budget_run.text
    run_body = saved_budget_run.json()
    assert Decimal(run_body["budget_amount"]) == Decimal("15000")
    assert len(run_body["created_purchase_orders"]) == 1


def test_demand_forecasting_po_edit_multiturn_and_sse_stream(api_context) -> None:
    client, _session_factory, business_id = api_context
    owner_headers = _login(client, "owner@gulfspark.ae", DEMO_USER_PASSWORD)

    # Check 30-day sales velocity demand forecasting on GS-PB-10K
    products = client.get(
        f"/api/v1/businesses/{business_id}/inventory/products",
        headers=owner_headers,
    ).json()
    pb = next(p for p in products if p["sku"] == "GS-PB-10K")
    assert Decimal(pb["avg_daily_sales"]) == Decimal("3.000")
    assert Decimal(pb["days_of_stock_left"]) == Decimal("4.0")
    assert pb["demand_risk"] == "LEAD_TIME_RISK"

    # Turn 1 via SSE stream
    with client.stream(
        "POST",
        f"/api/v1/businesses/{business_id}/agent/stream",
        headers=owner_headers,
        json={
            "message": "I have AED 10,000 for purchasing this month. Recommend reorders.",
            "create_draft_pos": True,
            "use_llm": False,
        },
    ) as resp:
        assert resp.status_code == 200
        events = [
            json.loads(line.removeprefix("data: "))
            for line in resp.iter_lines()
            if line.startswith("data: ")
        ]

    result_evt = next(e for e in events if e["type"] == "result")["data"]
    assert any(e["type"] == "status" for e in events)
    assert any(e["type"] == "token" for e in events)
    assert len(result_evt["demand_warnings"]) >= 1
    thread_id = result_evt["thread_id"]

    # Turn 2 on same thread_id: exclude Shenzhen Direct without restating budget
    turn2 = client.post(
        f"/api/v1/businesses/{business_id}/agent/run",
        headers=owner_headers,
        json={
            "message": "Actually exclude Shenzhen Direct and re-run.",
            "create_draft_pos": False,
            "use_llm": False,
            "thread_id": thread_id,
        },
    )
    assert turn2.status_code == 200, turn2.text
    t2_body = turn2.json()
    assert Decimal(t2_body["budget_amount"]) == Decimal("10000")
    supplier_names = {
        po["supplier_name"] for po in t2_body["recommendation_plan"]["proposed_orders"]
    }
    assert "Shenzhen Direct Gulf Hub" not in supplier_names

    # Edit first PENDING_APPROVAL PO -> bumps version to 2 & sets REQUIRES_REVIEW
    po_to_edit = result_evt["created_purchase_orders"][0]
    pos_list = client.get(
        f"/api/v1/businesses/{business_id}/purchase-orders",
        headers=owner_headers,
    ).json()
    po_detail = next(p for p in pos_list if p["id"] == po_to_edit["id"])
    edited = client.patch(
        f"/api/v1/businesses/{business_id}/purchase-orders/{po_detail['id']}",
        headers=owner_headers,
        json={
            "items": [
                {
                    "product_id": po_detail["items"][0]["product_id"],
                    "quantity": "30",
                    "unit_price": po_detail["items"][0]["unit_price"],
                    "tax_rate": "0.0500",
                }
            ],
            "notes": "Adjusted quantity after review",
        },
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["version"] == 2
    assert edited.json()["status"] == "REQUIRES_REVIEW"
