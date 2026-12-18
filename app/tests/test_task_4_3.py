from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.tools.business_tools import (
    create_claim_escalation,
    get_claim_status,
    get_missing_documents,
)
from app.ai.tools.langchain_tools import build_business_tools
from app.core.database import engine
from app.models.escalation import Escalation
from app.models.policy import Policy
from app.schemas.claim import ClaimCreate
from app.schemas.claim_document import ClaimDocumentCreate
from app.schemas.customer import CustomerCreate
from app.schemas.escalation import EscalationCreate
from app.schemas.policy import PolicyCreate
from app.services.claim_service import ClaimService
from app.services.customer_service import CustomerService
from app.services.document_service import DocumentService
from app.services.escalation_service import EscalationService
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


def _seed_claim(db: Session, policy_type: str = "motor"):
    customer = CustomerService(db).create_customer(
        CustomerCreate(
            full_name="Task 4.3 User",
            email=f"t43_{uuid4().hex[:8]}@example.com",
        )
    )
    today = date.today()
    policy = PolicyService(db).create_policy(
        PolicyCreate(
            customer_id=customer.id,
            policy_number=f"POL-T43-{uuid4().hex[:8]}",
            policy_type=policy_type,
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
            claim_number=f"CLM-T43-{uuid4().hex[:8]}",
            policy_id=policy.id,
            customer_id=customer.id,
            incident_date=today,
            description="Edge-case test claim",
            claimed_amount=Decimal("1500.00"),
        )
    )
    return customer, policy, claim


def test_escalation_lifecycle_and_conflict_handling(db_session: Session):
    _, _, claim = _seed_claim(db_session)

    # 1. Normalized reason is persisted in DB
    e1 = create_claim_escalation(db_session, claim.id, reason="  Delayed   inspection  ", priority="medium")
    assert e1["created"] is True
    assert e1["reason"] == "Delayed inspection"

    # 2. in_progress is treated as unresolved -> returns existing
    esc_row = db_session.get(Escalation, e1["escalation_id"])
    esc_row.status = "in_progress"
    db_session.flush()

    e2 = create_claim_escalation(db_session, claim.id, reason="Delayed inspection", priority="high")
    assert e2["escalation_id"] == e1["escalation_id"]

    # 3. Closed escalation does NOT block a new escalation for the same reason
    esc_row.status = "closed"
    db_session.flush()

    e3 = create_claim_escalation(db_session, claim.id, reason="Delayed inspection", priority="medium")
    assert e3["created"] is True
    assert e3["escalation_id"] != e1["escalation_id"]

    # 4. Simulated IntegrityError conflict returns existing unresolved escalation
    svc = EscalationService(db_session)
    existing_id = e3["escalation_id"]
    mock_existing = MagicMock(id=existing_id)
    svc.repo.get_unresolved_by_claim_and_reason = MagicMock(side_effect=[None, mock_existing])
    svc.repo.create = MagicMock(side_effect=IntegrityError("dup", {}, Exception("dup")))
    conflict_res = svc.create_escalation(
        EscalationCreate(claim_id=claim.id, reason="Delayed inspection", priority="medium")
    )
    assert conflict_res.id == existing_id


def test_missing_documents_edge_cases(db_session: Session):
    # 1. Motor claim with no submitted documents
    _, _, motor_claim = _seed_claim(db_session, policy_type="motor")
    m_res = get_missing_documents(db_session, motor_claim.id)
    assert m_res["completion_percentage"] == 0.0
    assert m_res["document_status"] == "incomplete"
    assert len(m_res["missing_documents"]) == 4

    # 2. Health claim with no submitted documents
    _, _, health_claim = _seed_claim(db_session, policy_type="health")
    h_res = get_missing_documents(db_session, health_claim.id)
    assert h_res["completion_percentage"] == 0.0
    assert h_res["document_status"] == "incomplete"
    assert len(h_res["missing_documents"]) == 4

    # 3. Duplicate submitted document types do not inflate completion
    doc_svc = DocumentService(db_session)
    for i in range(2):
        doc_svc.submit_document(
            motor_claim.id,
            ClaimDocumentCreate(
                file_name=f"police_{i}.pdf",
                file_type="application/pdf",
                file_path=f"/uploads/police_{i}.pdf",
                document_type="police_report",
            ),
        )
    dup_res = get_missing_documents(db_session, motor_claim.id)
    assert dup_res["completion_percentage"] == 25.0
    assert len(dup_res["missing_documents"]) == 3

    # 4. Unsupported policy type returns explicit undetermined result (not 100%)
    _, policy, unsupported_claim = _seed_claim(db_session, policy_type="motor")
    pol_row = db_session.get(Policy, policy.id)
    pol_row.policy_type = "pet_insurance"
    db_session.flush()

    unsup_res = get_missing_documents(db_session, unsupported_claim.id)
    assert unsup_res["document_status"] == "undetermined"
    assert unsup_res["completion_percentage"] is None
    assert "could not be determined" in unsup_res["detail"]


def test_langchain_session_factory_lifecycle():
    mock_session = MagicMock(spec=Session)
    mock_factory = MagicMock(return_value=mock_session)

    tools = {t.name: t for t in build_business_tools(session_factory=mock_factory)}
    tools["get_claim_status"].invoke({"claim_id": str(uuid4())})

    mock_factory.assert_called_once()
    mock_session.close.assert_called_once()
