import json
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai.tools.langchain_tools import build_business_tools
from app.core.database import engine
from app.schemas.claim import ClaimCreate
from app.schemas.customer import CustomerCreate
from app.schemas.policy import PolicyCreate
from app.services.claim_service import ClaimService
from app.services.customer_service import CustomerService
from app.services.policy_service import PolicyService

EXPECTED_TOOL_NAMES = [
    "get_customer_details",
    "get_policy_details",
    "get_claim_details",
    "get_claim_status",
    "get_required_documents",
    "get_submitted_documents",
    "get_missing_documents",
    "search_policy_documents",
    "create_claim_escalation",
]


@pytest.fixture()
def db_session():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def _seed_claim_graph(db: Session):
    customer = CustomerService(db).create_customer(
        CustomerCreate(
            full_name="LangChain Adapter User",
            email=f"lc_{uuid4().hex[:8]}@example.com",
        )
    )
    today = date.today()
    policy = PolicyService(db).create_policy(
        PolicyCreate(
            customer_id=customer.id,
            policy_number=f"POL-LC-{uuid4().hex[:8]}",
            policy_type="motor",
            status="active",
            coverage_amount=Decimal("50000.00"),
            deductible=Decimal("500.00"),
            premium=Decimal("1200.00"),
            start_date=today - timedelta(days=10),
            end_date=today + timedelta(days=355),
        )
    )
    claim = ClaimService(db).create_claim(
        ClaimCreate(
            claim_number=f"CLM-LC-{uuid4().hex[:8]}",
            policy_id=policy.id,
            customer_id=customer.id,
            incident_date=today,
            description="LangChain tool adapter test claim",
            claimed_amount=Decimal("1800.00"),
        )
    )
    return customer, policy, claim


def test_tools_are_valid_langchain_tools_and_hide_infrastructure(db_session: Session):
    mock_retriever = MagicMock()
    tools = build_business_tools(db=db_session, retriever=mock_retriever)

    assert len(tools) == 9
    names = [t.name for t in tools]
    assert names == EXPECTED_TOOL_NAMES
    assert len(set(names)) == 9

    for tool in tools:
        assert isinstance(tool, BaseTool)
        assert isinstance(tool, StructuredTool)
        assert isinstance(tool.description, str) and len(tool.description) > 20
        assert tool.args_schema is not None
        schema_fields = set(tool.args_schema.model_fields.keys())
        assert "db" not in schema_fields
        assert "retriever" not in schema_fields
        assert "session_factory" not in schema_fields


def test_tool_execution_and_json_serializability(db_session: Session):
    customer, policy, claim = _seed_claim_graph(db_session)

    mock_retriever = MagicMock()
    mock_retriever.retrieve.return_value = [
        {
            "chunk_id": "doc1_p1_c0",
            "text": "Standard deductible is $500.",
            "rrf_score": 0.032,
            "metadata": {
                "source_document": "motor_policy_v1.pdf",
                "page_number": 2,
                "section": "Section 2: Deductibles",
                "version": 1,
                "policy_id": str(policy.id),
            },
        }
    ]

    tools = {t.name: t for t in build_business_tools(db=db_session, retriever=mock_retriever)}

    c_out = tools["get_customer_details"].invoke({"customer_id": str(customer.id)})
    assert c_out["found"] is True
    assert json.dumps(c_out)

    p_out = tools["get_policy_details"].invoke({"policy_id": str(policy.id)})
    assert p_out["found"] is True
    assert json.dumps(p_out)

    cl_out = tools["get_claim_details"].invoke({"claim_id": str(claim.id)})
    assert cl_out["found"] is True
    assert json.dumps(cl_out)

    st_out = tools["get_claim_status"].invoke({"claim_id": str(claim.id)})
    assert st_out["status"] == "submitted"
    assert json.dumps(st_out)

    req_out = tools["get_required_documents"].invoke({"claim_id": str(claim.id)})
    assert "police_report" in req_out["required_documents"]
    assert json.dumps(req_out)

    sub_out = tools["get_submitted_documents"].invoke({"claim_id": str(claim.id)})
    assert sub_out["submitted_documents"] == []
    assert json.dumps(sub_out)

    miss_out = tools["get_missing_documents"].invoke({"claim_id": str(claim.id)})
    assert miss_out["completion_percentage"] == 0.0
    assert json.dumps(miss_out)

    rag_out = tools["search_policy_documents"].invoke(
        {"question": "What is the deductible?", "policy_id": str(policy.id)}
    )
    assert rag_out["found"] is True
    assert rag_out["sufficient_evidence"] is True
    assert json.dumps(rag_out)
    mock_retriever.retrieve.assert_called_once()

    esc_out = tools["create_claim_escalation"].invoke(
        {"claim_id": str(claim.id), "reason": "Manual review needed", "priority": "high"}
    )
    assert esc_out["created"] is True
    assert esc_out["status"] == "open"
    assert json.dumps(esc_out)


def test_invalid_inputs_and_missing_records(db_session: Session):
    tools = {t.name: t for t in build_business_tools(db=db_session, retriever=MagicMock())}

    # Invalid UUID rejected by Pydantic args_schema
    with pytest.raises(ValidationError):
        tools["get_customer_details"].invoke({"customer_id": "not-a-uuid"})

    # Invalid priority rejected by Pydantic args_schema
    with pytest.raises(ValidationError):
        tools["create_claim_escalation"].invoke(
            {"claim_id": str(uuid4()), "reason": "Test", "priority": "urgent"}
        )

    # Missing record handled gracefully
    missing_out = tools["get_claim_details"].invoke({"claim_id": str(uuid4())})
    assert missing_out["found"] is False
    assert missing_out["error"] == "not_found"


def test_internal_exception_does_not_leak_details():
    broken_factory = MagicMock(side_effect=RuntimeError("SECRET_DB_PASSWORD_LEAK"))
    tools = {t.name: t for t in build_business_tools(session_factory=broken_factory)}

    out = tools["get_customer_details"].invoke({"customer_id": str(uuid4())})
    assert out["found"] is False
    assert out["error"] == "internal_error"
    assert "SECRET_DB_PASSWORD_LEAK" not in json.dumps(out)
