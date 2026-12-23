from decimal import Decimal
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
