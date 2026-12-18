import logging
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai.tools.business_tools import (
    create_claim_escalation,
    get_claim_status,
    get_customer_details,
    get_policy_details,
    investigate_claim_policy_documents,
    validate_claim_ownership,
)
from app.ai.tools.langchain_tools import build_business_tools
from app.core.database import engine
from app.models.claim import Claim
from app.schemas.claim import ClaimCreate
from app.schemas.customer import CustomerCreate
from app.schemas.policy import PolicyCreate
from app.services.claim_service import ClaimService
from app.services.customer_service import CustomerService
from app.services.policy_service import PolicyService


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


def _seed_graph(db: Session):
    customer = CustomerService(db).create_customer(
        CustomerCreate(
            full_name="Task 4.2 User",
            email=f"t42_{uuid4().hex[:8]}@example.com",
            phone="+1-555-1234",
        )
    )
    today = date.today()
    policy = PolicyService(db).create_policy(
        PolicyCreate(
            customer_id=customer.id,
            policy_number=f"POL-T42-{uuid4().hex[:8]}",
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
            claim_number=f"CLM-T42-{uuid4().hex[:8]}",
            policy_id=policy.id,
            customer_id=customer.id,
            incident_date=today,
            description="SENSITIVE_RAW_CLAIM_DESCRIPTION_XYZ",
            claimed_amount=Decimal("2000.00"),
        )
    )
    return customer, policy, claim


def test_ownership_validation_and_derived_policy_search(db_session: Session):
    customer, policy, claim = _seed_graph(db_session)

    # 1. Valid relationship
    res = validate_claim_ownership(db_session, claim.id)
    assert res["valid"] is True
    assert res["policy_id"] == str(policy.id)

    # 2. Nonexistent claim
    missing = validate_claim_ownership(db_session, uuid4())
    assert missing["valid"] is False
    assert missing["error"] == "claim_not_found"

    # 3. Investigation derives policy_id from claim record
    mock_retriever = MagicMock()
    mock_retriever.retrieve.return_value = [
        {
            "chunk_id": "c1",
            "text": "Deductible is $500.",
            "rrf_score": 0.03,
            "metadata": {
                "source_document": "motor.pdf",
                "page_number": 1,
                "section": "Deductibles",
                "version": 1,
                "policy_id": str(policy.id),
            },
        }
    ]
    inv = investigate_claim_policy_documents(
        db=db_session,
        claim_id=claim.id,
        question="What is the deductible?",
        retriever=mock_retriever,
    )
    assert inv["found"] is True
    mock_retriever.retrieve.assert_called_once()
    assert mock_retriever.retrieve.call_args.kwargs["policy_id"] == str(policy.id)

    # 4. Mismatched policy/customer stops investigation before retrieval
    other_customer = CustomerService(db_session).create_customer(
        CustomerCreate(full_name="Other", email=f"other_{uuid4().hex[:8]}@example.com")
    )
    claim_row = db_session.get(Claim, claim.id)
    claim_row.customer_id = other_customer.id
    db_session.flush()

    mock_retriever.reset_mock()
    bad_inv = investigate_claim_policy_documents(
        db=db_session,
        claim_id=claim.id,
        question="What is the deductible?",
        retriever=mock_retriever,
    )
    assert bad_inv["found"] is False
    assert bad_inv["error"] == "ownership_mismatch"
    mock_retriever.retrieve.assert_not_called()


def test_escalation_idempotency_and_safety(db_session: Session):
    _, _, claim = _seed_graph(db_session)

    # First escalation creates record
    e1 = create_claim_escalation(
        db=db_session,
        claim_id=claim.id,
        reason="Missing   police   report",
        priority="high",
    )
    assert e1["created"] is True

    # Repeated equivalent escalation (whitespace-normalized) returns same escalation_id
    e2 = create_claim_escalation(
        db=db_session,
        claim_id=claim.id,
        reason="  Missing police report  ",
        priority="high",
    )
    assert e2["created"] is True
    assert e2["escalation_id"] == e1["escalation_id"]

    # Different reason creates a separate escalation
    e3 = create_claim_escalation(
        db=db_session,
        claim_id=claim.id,
        reason="High claimed amount",
        priority="medium",
    )
    assert e3["created"] is True
    assert e3["escalation_id"] != e1["escalation_id"]

    # Claim status remains unchanged
    assert get_claim_status(db_session, claim.id)["status"] == "submitted"

    # Nonexistent claim rejected
    missing_esc = create_claim_escalation(db=db_session, claim_id=uuid4(), reason="Test")
    assert missing_esc["created"] is False
    assert missing_esc["error"] == "not_found"

    # Invalid priority rejected
    bad_prio = create_claim_escalation(db=db_session, claim_id=claim.id, reason="Test", priority="urgent")
    assert bad_prio["error"] == "validation_error"


def test_privacy_minimization_and_logging(db_session: Session, caplog):
    customer, policy, _ = _seed_graph(db_session)

    with caplog.at_level(logging.INFO):
        c_out = get_customer_details(db_session, customer.id)
        p_out = get_policy_details(db_session, policy.id)

    assert "email" not in c_out
    assert "premium" not in p_out

    # LangChain adapters preserve minimized outputs
    tools = {t.name: t for t in build_business_tools(db=db_session, retriever=MagicMock())}
    lc_c = tools["get_customer_details"].invoke({"customer_id": str(customer.id)})
    lc_p = tools["get_policy_details"].invoke({"policy_id": str(policy.id)})
    assert "email" not in lc_c
    assert "premium" not in lc_p

    # Sensitive descriptions and emails not in logs
    assert "SENSITIVE_RAW_CLAIM_DESCRIPTION_XYZ" not in caplog.text
    assert customer.email not in caplog.text
