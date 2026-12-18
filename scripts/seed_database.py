import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_DNS, uuid5

# Ensure project root is on sys.path when running as a script
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.database import SessionLocal
from app.models.claim import Claim
from app.models.claim_document import ClaimDocument
from app.models.customer import Customer
from app.models.policy import Policy


def deterministic_uuid(key: str):
    return uuid5(NAMESPACE_DNS, f"insureassist.seed.{key}")


def seed_database() -> None:
    db = SessionLocal()
    try:
        # 1. 10 Fictional Customers
        customers_data = [
            ("Aarav Sharma", "aarav.sharma@example.com", "+1-555-0101", date(1988, 3, 14), "101 Maple St, Austin, TX"),
            ("Maya Lin", "maya.lin@example.com", "+1-555-0102", date(1992, 7, 22), "202 Oak Ave, Seattle, WA"),
            ("Liam O'Connor", "liam.oconnor@example.com", "+1-555-0103", date(1985, 11, 5), "303 Pine Rd, Boston, MA"),
            ("Sofia Rodriguez", "sofia.rodriguez@example.com", "+1-555-0104", date(1990, 1, 30), "404 Cedar Blvd, Miami, FL"),
            ("Noah Patel", "noah.patel@example.com", "+1-555-0105", date(1979, 9, 18), "505 Birch Ln, Chicago, IL"),
            ("Emma Watson", "emma.watson@example.com", "+1-555-0106", date(1995, 4, 12), "606 Elm St, Denver, CO"),
            ("Ethan Brooks", "ethan.brooks@example.com", "+1-555-0107", date(1983, 6, 25), "707 Spruce Dr, Portland, OR"),
            ("Chloe Kim", "chloe.kim@example.com", "+1-555-0108", date(1991, 12, 3), "808 Walnut Ct, San Diego, CA"),
            ("Lucas Meyer", "lucas.meyer@example.com", "+1-555-0109", date(1987, 8, 19), "909 Ash Way, Phoenix, AZ"),
            ("Zara Ali", "zara.ali@example.com", "+1-555-0110", date(1994, 2, 27), "1010 Willow Pl, Atlanta, GA"),
        ]

        customers: list[Customer] = []
        for idx, (name, email, phone, dob, addr) in enumerate(customers_data, start=1):
            cid = deterministic_uuid(f"customer.{idx}")
            existing = db.get(Customer, cid)
            if existing is None:
                existing = Customer(
                    id=cid,
                    full_name=name,
                    email=email,
                    phone=phone,
                    date_of_birth=dob,
                    address=addr,
                )
                db.add(existing)
            customers.append(existing)
        db.flush()

        # 2. 10 Insurance Policies (motor & health, varied statuses)
        policies_data = [
            (0, "POL-MTR-1001", "motor", "active", Decimal("50000.00"), Decimal("500.00"), Decimal("1200.00"), date(2026, 1, 1), date(2027, 1, 1)),
            (1, "POL-HLT-1002", "health", "active", Decimal("100000.00"), Decimal("1000.00"), Decimal("2400.00"), date(2026, 2, 1), date(2027, 2, 1)),
            (2, "POL-MTR-1003", "motor", "active", Decimal("35000.00"), Decimal("750.00"), Decimal("980.00"), date(2026, 3, 1), date(2027, 3, 1)),
            (3, "POL-HLT-1004", "health", "active", Decimal("150000.00"), Decimal("1500.00"), Decimal("3100.00"), date(2026, 1, 15), date(2027, 1, 15)),
            (4, "POL-MTR-1005", "motor", "expired", Decimal("40000.00"), Decimal("500.00"), Decimal("1100.00"), date(2024, 1, 1), date(2025, 1, 1)),
            (5, "POL-HLT-1006", "health", "active", Decimal("80000.00"), Decimal("500.00"), Decimal("1950.00"), date(2026, 4, 1), date(2027, 4, 1)),
            (6, "POL-MTR-1007", "motor", "cancelled", Decimal("45000.00"), Decimal("1000.00"), Decimal("1050.00"), date(2026, 1, 1), date(2027, 1, 1)),
            (7, "POL-HLT-1008", "health", "active", Decimal("120000.00"), Decimal("1000.00"), Decimal("2600.00"), date(2026, 5, 1), date(2027, 5, 1)),
            (8, "POL-MTR-1009", "motor", "active", Decimal("60000.00"), Decimal("500.00"), Decimal("1400.00"), date(2026, 6, 1), date(2027, 6, 1)),
            (9, "POL-HLT-1010", "health", "pending", Decimal("90000.00"), Decimal("750.00"), Decimal("2100.00"), date(2026, 7, 1), date(2027, 7, 1)),
        ]

        policies: list[Policy] = []
        for idx, (c_idx, p_num, p_type, p_status, cov, ded, prem, s_date, e_date) in enumerate(policies_data, start=1):
            pid = deterministic_uuid(f"policy.{idx}")
            existing = db.get(Policy, pid)
            if existing is None:
                existing = Policy(
                    id=pid,
                    customer_id=customers[c_idx].id,
                    policy_number=p_num,
                    policy_type=p_type,
                    status=p_status,
                    coverage_amount=cov,
                    deductible=ded,
                    premium=prem,
                    start_date=s_date,
                    end_date=e_date,
                )
                db.add(existing)
            policies.append(existing)
        db.flush()

        # 3. 15 Claims (valid customer-policy pairs, varied statuses)
        claims_data = [
            (0, "CLM-2026-0001", "submitted", date(2026, 10, 1), "Rear-end collision at intersection", Decimal("4500.00"), None),
            (0, "CLM-2026-0002", "under_review", date(2026, 10, 15), "Windshield crack from highway debris", Decimal("850.00"), None),
            (1, "CLM-2026-0003", "approved", date(2026, 9, 20), "Emergency appendectomy hospitalization", Decimal("12500.00"), Decimal("11500.00")),
            (1, "CLM-2026-0004", "settled", date(2026, 8, 10), "Outpatient MRI and specialist consultation", Decimal("2200.00"), Decimal("1200.00")),
            (2, "CLM-2026-0005", "escalated", date(2026, 11, 2), "Multi-vehicle pileup on interstate", Decimal("18500.00"), None),
            (2, "CLM-2026-0006", "rejected", date(2026, 9, 5), "Cosmetic scratch repair outside coverage", Decimal("400.00"), None),
            (3, "CLM-2026-0007", "submitted", date(2026, 11, 10), "Orthopedic knee surgery and physical therapy", Decimal("16000.00"), None),
            (3, "CLM-2026-0008", "under_review", date(2026, 10, 22), "Diagnostic lab panel and cardiology follow-up", Decimal("1800.00"), None),
            (5, "CLM-2026-0009", "approved", date(2026, 10, 28), "Inpatient pneumonia treatment", Decimal("7400.00"), Decimal("6900.00")),
            (5, "CLM-2026-0010", "submitted", date(2026, 11, 18), "Prescription medication and urgent care visit", Decimal("650.00"), None),
            (7, "CLM-2026-0011", "escalated", date(2026, 11, 5), "Specialized oncology infusion therapy", Decimal("24000.00"), None),
            (7, "CLM-2026-0012", "settled", date(2026, 9, 12), "Annual preventive surgery follow-up", Decimal("3200.00"), Decimal("2200.00")),
            (8, "CLM-2026-0013", "under_review", date(2026, 11, 14), "Side-impact door and fender damage", Decimal("5600.00"), None),
            (8, "CLM-2026-0014", "submitted", date(2026, 11, 25), "Parking lot bumper damage", Decimal("1450.00"), None),
            (8, "CLM-2026-0015", "approved", date(2026, 10, 30), "Theft of catalytic converter", Decimal("2900.00"), Decimal("2400.00")),
        ]

        claims: list[Claim] = []
        for idx, (p_idx, c_num, c_status, inc_date, desc, claimed_amt, approved_amt) in enumerate(claims_data, start=1):
            clid = deterministic_uuid(f"claim.{idx}")
            policy = policies[p_idx]
            existing = db.get(Claim, clid)
            if existing is None:
                existing = Claim(
                    id=clid,
                    claim_number=c_num,
                    policy_id=policy.id,
                    customer_id=policy.customer_id,
                    status=c_status,
                    incident_date=inc_date,
                    description=desc,
                    claimed_amount=claimed_amt,
                    approved_amount=approved_amt,
                )
                db.add(existing)
            claims.append(existing)
        db.flush()

        # 4. 30 Submitted Claim Document Records (2 per claim, varied doc types)
        motor_doc_pairs = [
            ("police_report", "repair_estimate"),
            ("driver_license", "damage_photo"),
            ("police_report", "damage_photo"),
        ]
        health_doc_pairs = [
            ("medical_bill", "discharge_summary"),
            ("prescription", "diagnostic_report"),
            ("medical_bill", "prescription"),
        ]

        doc_counter = 1
        for idx, claim in enumerate(claims):
            policy = next(p for p in policies if p.id == claim.policy_id)
            if policy.policy_type == "motor":
                pair = motor_doc_pairs[idx % len(motor_doc_pairs)]
            else:
                pair = health_doc_pairs[idx % len(health_doc_pairs)]

            for doc_type in pair:
                did = deterministic_uuid(f"document.{doc_counter}")
                existing = db.get(ClaimDocument, did)
                if existing is None:
                    existing = ClaimDocument(
                        id=did,
                        claim_id=claim.id,
                        file_name=f"{claim.claim_number.lower()}_{doc_type}.pdf",
                        file_type="application/pdf",
                        file_path=f"/uploads/claims/{claim.claim_number}/{doc_type}.pdf",
                        document_type=doc_type,
                        extracted_text=f"Sample extracted text for {doc_type} on {claim.claim_number}.",
                    )
                    db.add(existing)
                doc_counter += 1

        db.commit()
        print("Seeded database successfully: 10 customers, 10 policies, 15 claims, 30 documents.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
