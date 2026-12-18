import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
from sqlalchemy import create_engine, text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import settings

BASE_URL = "http://127.0.0.1:8011"


def _start_uvicorn(env: dict[str, str]) -> subprocess.Popen:
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8011",
        ],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            r = httpx.get(f"{BASE_URL}/api/v1/health/ready", timeout=2.0)
            if r.status_code == 200:
                return proc
        except Exception:
            pass
        time.sleep(0.5)
    proc.terminate()
    raise RuntimeError("Uvicorn failed to become ready within 30s.")


def _stop_uvicorn(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def main() -> None:
    env = os.environ.copy()
    env["DOCUMENT_STORAGE_BACKEND"] = "postgres"

    pdf_bytes = (PROJECT_ROOT / "data" / "policies" / "motor_policy_v1.pdf").read_bytes()
    expected_sha = hashlib.sha256(pdf_bytes).hexdigest()

    proc1 = None
    proc2 = None
    customer_id = None
    policy_id = None
    document_id = None
    tmp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".json")
    tmp_path = Path(tmp_file.name)
    tmp_file.close()

    try:
        # 1. Start Uvicorn #1
        print("Starting Uvicorn process #1...")
        proc1 = _start_uvicorn(env)

        with httpx.Client(base_url=BASE_URL, timeout=30.0) as client:
            c_resp = client.post(
                "/api/v1/customers",
                json={
                    "full_name": "Restart Persistence User",
                    "email": f"restart_{uuid4().hex[:8]}@example.com",
                },
            )
            c_resp.raise_for_status()
            customer_id = c_resp.json()["id"]

            today = date.today()
            p_resp = client.post(
                "/api/v1/policies",
                json={
                    "customer_id": customer_id,
                    "policy_number": f"POL-RST-{uuid4().hex[:8]}",
                    "policy_type": "motor",
                    "status": "active",
                    "coverage_amount": "50000.00",
                    "deductible": "500.00",
                    "premium": "1200.00",
                    "start_date": today.isoformat(),
                    "end_date": (today + timedelta(days=365)).isoformat(),
                },
            )
            p_resp.raise_for_status()
            policy_id = p_resp.json()["id"]

            up_resp = client.post(
                "/api/v1/documents/upload",
                data={"policy_id": policy_id},
                files={"file": ("motor_policy_v1.pdf", pdf_bytes, "application/pdf")},
            )
            up_resp.raise_for_status()
            document_id = up_resp.json()["id"]

        tmp_path.write_text(json.dumps({"document_id": document_id, "sha256": expected_sha}))
        print(f"Uploaded document {document_id} on Uvicorn #1.")

        # 2. Stop Uvicorn #1 completely
        print("Stopping Uvicorn process #1...")
        _stop_uvicorn(proc1)
        proc1 = None

        # 3. Start Uvicorn #2
        print("Starting Uvicorn process #2...")
        proc2 = _start_uvicorn(env)
        saved = json.loads(tmp_path.read_text())

        with httpx.Client(base_url=BASE_URL, timeout=30.0) as client:
            dl_resp = client.get(f"/api/v1/documents/{saved['document_id']}/download")
            dl_resp.raise_for_status()
            downloaded = dl_resp.content
            assert downloaded == pdf_bytes, "Downloaded bytes do not match original PDF!"
            assert hashlib.sha256(downloaded).hexdigest() == saved["sha256"], "SHA-256 mismatch!"
            print("Verified exact binary equality and SHA-256 on Uvicorn #2!")

            del_resp = client.delete(f"/api/v1/documents/{saved['document_id']}")
            assert del_resp.status_code == 204, f"Unexpected delete status: {del_resp.status_code}"
            document_id = None
            print("Deleted document via API.")

        # 4. Verify policy_document_blobs row is removed
        eng = create_engine(settings.DATABASE_URL)
        with eng.connect() as conn:
            blob_count = conn.execute(
                text("SELECT COUNT(*) FROM policy_document_blobs WHERE document_id = :id"),
                {"id": saved["document_id"]},
            ).scalar()
            assert blob_count == 0, "Blob row was not removed!"
        eng.dispose()
        print("Verified policy_document_blobs row removed. Test PASSED!")

    finally:
        _stop_uvicorn(proc1)
        _stop_uvicorn(proc2)
        if tmp_path.exists():
            tmp_path.unlink()

        eng = create_engine(settings.DATABASE_URL)
        with eng.connect() as conn:
            if document_id:
                conn.execute(text("DELETE FROM policy_document_blobs WHERE document_id = :id"), {"id": document_id})
                conn.execute(text("DELETE FROM policy_documents WHERE id = :id"), {"id": document_id})
            if policy_id:
                conn.execute(text("DELETE FROM policies WHERE id = :id"), {"id": policy_id})
            if customer_id:
                conn.execute(text("DELETE FROM customers WHERE id = :id"), {"id": customer_id})
            conn.commit()
        eng.dispose()
        print("Cleanup complete.")


if __name__ == "__main__":
    main()
