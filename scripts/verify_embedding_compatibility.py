import statistics
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.ingestion.embeddings import EmbeddingService


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def main() -> None:
    passages = [
        f"Clause {i}: Collision coverage applies up to ${50000 + i * 100} with a ${500 + (i % 5) * 100} deductible."
        for i in range(100)
    ]

    st_svc = EmbeddingService(backend="sentence_transformers")
    fe_svc = EmbeddingService(backend="fastembed")

    st_vecs = st_svc.embed_texts(passages)
    fe_vecs = fe_svc.embed_texts(passages)

    sims = [cosine(a, b) for a, b in zip(st_vecs, fe_vecs)]
    print(f"100-passage cosine similarity:")
    print(f"  Mean:   {statistics.mean(sims):.6f}")
    print(f"  Median: {statistics.median(sims):.6f}")
    print(f"  Min:    {min(sims):.6f}")
    print(f"  Max:    {max(sims):.6f}")

    # Top-3 nearest-neighbour ranking consistency for 5 queries
    queries = [
        "What is the collision deductible?",
        "Coverage limit for vehicle collision",
        "Deductible amount for clause 10",
        "Maximum payout for collision",
        "Policy clause 50 deductible",
    ]
    overlaps = []
    for q in queries:
        st_q = st_svc.embed_query(q)
        fe_q = fe_svc.embed_query(q)
        st_top3 = sorted(range(100), key=lambda i: cosine(st_q, st_vecs[i]), reverse=True)[:3]
        fe_top3 = sorted(range(100), key=lambda i: cosine(fe_q, fe_vecs[i]), reverse=True)[:3]
        overlaps.append(len(set(st_top3) & set(fe_top3)) / 3.0)
    print(f"Top-3 NN overlap across 5 queries: {statistics.mean(overlaps) * 100:.1f}%")


if __name__ == "__main__":
    main()
