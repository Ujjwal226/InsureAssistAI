from pathlib import Path


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_multipage_pdf(pages_lines: list[list[str]], output_path: Path) -> None:
    """Build a valid multi-page PDF 1.4 document using pure Python."""
    objects: list[bytes] = []

    # 1: Catalog, 2: Pages, 3: Font
    num_pages = len(pages_lines)
    page_obj_ids = [4 + i * 2 for i in range(num_pages)]
    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)

    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {num_pages} >>\nendobj\n".encode("latin-1"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    for i, lines in enumerate(pages_lines):
        page_id = 4 + i * 2
        content_id = page_id + 1

        stream_cmds = ["BT", "/F1 11 Tf", "50 750 Td", "14 TL"]
        for line in lines:
            escaped = _escape_pdf_text(line)
            stream_cmds.append(f"({escaped}) Tj T*")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")

        page_obj = (
            f"{page_id} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>\n"
            f"endobj\n"
        ).encode("latin-1")
        content_obj = (
            f"{content_id} 0 obj\n"
            f"<< /Length {len(stream_bytes)} >>\n"
            f"stream\n"
        ).encode("latin-1") + stream_bytes + b"\nendstream\nendobj\n"

        objects.append(page_obj)
        objects.append(content_obj)

    header = b"%PDF-1.4\n"
    body = bytearray()
    offsets: list[int] = [0]
    current_offset = len(header)

    for obj in objects:
        offsets.append(current_offset)
        body.extend(obj)
        current_offset += len(obj)

    xref_offset = current_offset
    xref_lines = [f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"]
    for off in offsets[1:]:
        xref_lines.append(f"{off:010d} 00000 n \n")

    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(header + bytes(body) + "".join(xref_lines).encode("latin-1") + trailer.encode("latin-1"))


def generate_all_synthetic_pdfs() -> list[Path]:
    out_dir = Path("data/policies")

    motor_v1 = [
        [
            "INSUREASSIST MOTOR INSURANCE POLICY - VERSION 1",
            "Policy Number: POL-MTR-1001",
            "",
            "Section 1: Coverage Details",
            "1.1 Collision Coverage: Covers physical damage to the insured vehicle caused by",
            "collision with another vehicle or object, up to the coverage limit of $50,000.",
            "1.2 Comprehensive Coverage: Covers theft, vandalism, fire, hail, and flood damage.",
            "1.3 Third-Party Liability: Covers bodily injury and property damage to third parties.",
        ],
        [
            "Section 2: Deductibles and Exclusions",
            "2.1 Standard Deductible: A $500 deductible applies per collision or comprehensive claim.",
            "2.2 Exclusions: This policy does NOT cover:",
            "  (a) Intentional damage or racing.",
            "  (b) Driving under the influence of alcohol or controlled substances.",
            "  (c) Normal wear and tear, mechanical breakdown, or cosmetic scratches.",
            "  (d) Commercial ride-sharing unless an endorsement is attached.",
        ],
        [
            "Section 3: Claim Procedures and Required Documentation",
            "3.1 Notice of Loss: Claims must be reported within 7 days of the incident.",
            "3.2 Required Documents: police_report, repair_estimate, driver_license, damage_photo.",
            "3.3 Policy Conditions: The insured must cooperate with inspections and investigations.",
        ],
    ]

    motor_v2 = [
        [
            "INSUREASSIST MOTOR INSURANCE POLICY - VERSION 2",
            "Policy Number: POL-MTR-1001",
            "",
            "Section 1: Updated Coverage Details",
            "1.1 Collision Coverage: Covers physical damage up to $50,000, including roadside towing",
            "up to $500 per incident.",
            "1.2 Glass Repair: Windshield chip repair is covered with $0 deductible.",
        ],
        [
            "Section 2: Deductibles and Exclusions",
            "2.1 Standard Deductible: $500 per claim ($0 for windshield chip repair).",
            "2.2 Exclusions: Racing, DUI, wear and tear, and unauthorized commercial use.",
            "Section 3: Required Documentation",
            "3.1 Required Documents: police_report, repair_estimate, driver_license, damage_photo.",
        ],
    ]

    health_v1 = [
        [
            "INSUREASSIST HEALTH INSURANCE POLICY - VERSION 1",
            "Policy Number: POL-HLT-1002",
            "",
            "Section 1: Coverage Details",
            "1.1 Inpatient Hospitalization: Covers room, board, ICU, and surgical fees up to $100,000.",
            "1.2 Outpatient & Diagnostics: Covers specialist consultations, MRI, and lab panels.",
            "1.3 Emergency Care: 24/7 emergency room visits are covered without prior authorization.",
        ],
        [
            "Section 2: Deductibles and Exclusions",
            "2.1 Annual Deductible: $1,000 per policy year before coinsurance applies.",
            "2.2 Exclusions: This policy does NOT cover:",
            "  (a) Elective cosmetic surgery.",
            "  (b) Experimental or unapproved treatments.",
            "  (c) Pre-existing conditions during the first 12 months waiting period.",
        ],
        [
            "Section 3: Claim Procedures and Required Documentation",
            "3.1 Reimbursement Timeline: Submit claims within 30 days of hospital discharge.",
            "3.2 Required Documents: medical_bill, discharge_summary, prescription, diagnostic_report.",
        ],
    ]

    files = [
        (out_dir / "motor_policy_v1.pdf", motor_v1),
        (out_dir / "motor_policy_v2.pdf", motor_v2),
        (out_dir / "health_policy_v1.pdf", health_v1),
    ]
    paths: list[Path] = []
    for path, pages in files:
        build_multipage_pdf(pages, path)
        paths.append(path)
        print(f"Generated {path}")
    return paths


if __name__ == "__main__":
    generate_all_synthetic_pdfs()
