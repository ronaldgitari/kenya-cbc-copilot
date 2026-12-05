"""Turn curriculum passages into vectors, using a small LOCAL model.

Why local instead of the GPT-6 API: embeddings are a one-time, bulk, CPU-friendly
job (hundreds to low thousands of short passages), not a latency-sensitive runtime
call. Running them locally means ingestion isn't blocked by API billing, and avoids
paying per-token for something that doesn't need a large hosted model at all.

sentence-transformers' "all-MiniLM-L6-v2" outputs 384-dimensional vectors -- the
exact dimension already locked in by the December 2026 pgvector benchmark and the
curriculum_passages.embedding column. If this model is swapped later, DIM and the
column's vector(384) must change together.
"""
from functools import lru_cache

try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    raise SystemExit(
        "Missing dependency. Run: pip install sentence-transformers\n"
        "(This pulls in PyTorch too -- it's a bigger install than the other "
        "requirements, but it only runs at ingestion time, not at runtime.)"
    )

MODEL_NAME = "all-MiniLM-L6-v2"
DIM = 384


@lru_cache(maxsize=1)
def _model() -> SentenceTransformer:
    return SentenceTransformer(MODEL_NAME)


def embed(texts: list[str]) -> list[list[float]]:
    """Embed a batch of passages. Returns one 384-float list per input text."""
    if not texts:
        return []
    vectors = _model().encode(texts, show_progress_bar=False, normalize_embeddings=True)
    return [v.tolist() for v in vectors]


if __name__ == "__main__":
    sample = ["Learners explore the properties of simple machines.", "Define a lever."]
    out = embed(sample)
    print(f"Embedded {len(out)} texts, each with {len(out[0])} dimensions")
