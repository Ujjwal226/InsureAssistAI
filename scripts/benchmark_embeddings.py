import ctypes
import ctypes.wintypes
import time
from pathlib import Path
import sys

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
    base_rss, base_peak = get_rss_mb()
    print(f"Baseline RSS: {base_rss:.1f} MB (Peak: {base_peak:.1f} MB)")

    t0 = time.perf_counter()
    from app.ai.ingestion.embeddings import EmbeddingService
    imp_rss, imp_peak = get_rss_mb()
    print(f"After import RSS: {imp_rss:.1f} MB (Peak: {imp_peak:.1f} MB) [{time.perf_counter() - t0:.2f}s]")

    t1 = time.perf_counter()
    svc = EmbeddingService()
    _ = svc.model
    load_rss, load_peak = get_rss_mb()
    print(f"After model load RSS: {load_rss:.1f} MB (Peak: {load_peak:.1f} MB) [{time.perf_counter() - t1:.2f}s]")

    sample_texts = [
        "Collision coverage pays up to $50,000 with a $500 deductible.",
        "Comprehensive coverage includes theft, fire, hail, and flood damage.",
        "Emergency room visits are covered 24/7 without prior authorization.",
        "Pre-existing conditions have a 12-month waiting period.",
    ] * 4  # 16 chunks

    t2 = time.perf_counter()
    batch_embs = svc.embed_texts(sample_texts)
    batch_ms = (time.perf_counter() - t2) * 1000
    batch_rss, batch_peak = get_rss_mb()
    print(f"Batch (16 texts): {batch_ms:.1f} ms | Dim: {len(batch_embs[0])} | RSS: {batch_rss:.1f} MB (Peak: {batch_peak:.1f} MB)")

    t3 = time.perf_counter()
    q_emb = svc.embed_query("What is the standard collision deductible?")
    q_ms = (time.perf_counter() - t3) * 1000
    norm = sum(x * x for x in q_emb) ** 0.5
    print(f"Single query: {q_ms:.1f} ms | Dim: {len(q_emb)} | L2 norm: {norm:.6f}")


if __name__ == "__main__":
    main()
