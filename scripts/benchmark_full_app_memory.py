import ctypes
import ctypes.wintypes
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.wintypes.DWORD),
        ("PageFaultCount", ctypes.wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def get_rss_mb() -> tuple[float, float]:
    counters = PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
    kernel32 = ctypes.windll.kernel32
    kernel32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
    handle = kernel32.GetCurrentProcess()
    psapi = ctypes.windll.psapi
    psapi.GetProcessMemoryInfo.argtypes = [
        ctypes.wintypes.HANDLE,
        ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
        ctypes.wintypes.DWORD,
    ]
    psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
    return counters.WorkingSetSize / (1024 * 1024), counters.PeakWorkingSetSize / (1024 * 1024)


def main() -> None:
    print(f"Baseline RSS: {get_rss_mb()[0]:.1f} MB")

    from fastapi.testclient import TestClient
    from app.core.config import settings
    from app.main import app
    from app.ai.ingestion.embeddings import get_embedding_service

    print(f"After FastAPI + SQLAlchemy + LangGraph import RSS: {get_rss_mb()[0]:.1f} MB")

    emb = get_embedding_service()
    _ = emb.model
    print(f"After FastEmbed model load RSS: {get_rss_mb()[0]:.1f} MB (Peak: {get_rss_mb()[1]:.1f} MB)")

    from fastapi.testclient import TestClient
    from app.core.config import settings
    from app.main import app

    with TestClient(app, headers={"Authorization": f"Bearer {settings.API_KEY}"}) as client:
        t0 = time.perf_counter()
        for i in range(10):
            r = client.get("/api/v1/health/ready")
            assert r.status_code == 200
            _ = emb.embed_query(f"What is the deductible for claim {i}?")
        elapsed = (time.perf_counter() - t0) * 1000
        rss, peak = get_rss_mb()
        print(f"After 10 health+embed requests ({elapsed:.1f} ms): RSS: {rss:.1f} MB (Peak: {peak:.1f} MB)")


if __name__ == "__main__":
    main()

    # Also exercise Policy RAG query & Investigation endpoint (mocked Groq)
    from unittest.mock import MagicMock
    from types import SimpleNamespace
    import app.services.rag_service as rag_mod

    mock_groq = MagicMock()
    mock_groq.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"relevant_policy_clauses": [], "coverage_considerations": [], "applicable_exclusions": [], "inconsistencies": [], "potential_concerns": [], "recommended_next_actions": [], "requires_human_review": false, "uncertainty_notes": []}'))]
    )
    rag_mod.Groq = lambda **kwargs: mock_groq

    from fastapi.testclient import TestClient
    from app.core.config import settings
    from app.main import app

    with TestClient(app, headers={"Authorization": f"Bearer {settings.API_KEY}"}) as client:
        t_rag = time.perf_counter()
        r_rag = client.post("/api/v1/chat/policy-query", json={"question": "What is the deductible?", "top_k": 3})
        rag_ms = (time.perf_counter() - t_rag) * 1000
        rss_rag, peak_rag = get_rss_mb()
        print(f"After Policy RAG query ({r_rag.status_code}, {rag_ms:.1f} ms): RSS: {rss_rag:.1f} MB (Peak: {peak_rag:.1f} MB)")
