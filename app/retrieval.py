"""
retrieval.py

Semantic search over the SHL catalog using FAISS + metadata.pkl.

Keeps the original metadata.pkl approach (separate from catalog_loader)
since build_index.py likely serialises richer per-item dicts into that file.

Fixes vs original:
- Relative paths so it works on any OS / deployment (no hardcoded paths)
- Singletons: model, index, and metadata loaded once at import, not per-call
- Bounds check on idx before appending (avoids IndexError if index > metadata)
- Returns only results list (not a tuple), consistent with how recommander uses it
"""

import os
import pickle

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

# ---------------------------------------------------------------------------
# Singletons — loaded once, reused across every call
# ---------------------------------------------------------------------------
_BASE = os.path.join(os.path.dirname(__file__), "..", "embeddings")

_model = SentenceTransformer("all-MiniLM-L6-v2")
_index = faiss.read_index(os.path.join(_BASE, "faiss.index"))

with open(os.path.join(_BASE, "metadata.pkl"), "rb") as _f:
    _metadata: list = pickle.load(_f)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def semantic_search(query: str, top_k: int = 10) -> list:
    """
    Return up to top_k catalog items ranked by cosine similarity to query.
    Vectors are normalized so inner product = cosine similarity.
    """
    emb = _model.encode([query], normalize_embeddings=True)
    _, indices = _index.search(np.array(emb).astype("float32"), top_k)

    results = []
    for idx in indices[0]:
        if 0 <= idx < len(_metadata):
            results.append(_metadata[idx])
    return results