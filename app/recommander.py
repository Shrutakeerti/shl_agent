# """
# Retrieval + ranking for SHL assessments.

# Fixed issues vs original:
# - Removed hardcoded Windows path; uses relative path via catalog_loader
# - Fixed indentation bug where test_type was computed outside the loop
#   and recommendations.append() only ran under the cognitive branch
# - Deduplicated FAISS / model loading (shared with retrieval.py via this module)
# - test_type inference now covers all three branches before appending
# """

# from app.catalog_loader import get_catalog
# from app.retrieval import semantic_search as _semantic_search   # single source of truth


# # ---------------------------------------------------------------------------
# # Test-type inference
# # ---------------------------------------------------------------------------
# _PERSONALITY_KEYWORDS = {
#     "personality", "opq", "behavior", "behaviour", "motivational",
#     "values", "traits", "interpersonal",
# }
# _COGNITIVE_KEYWORDS = {
#     "cognitive", "aptitude", "reasoning", "numerical", "verbal",
#     "inductive", "deductive", "abstract", "critical thinking",
# }
# _SKILL_KEYWORDS = {
#     "java", "python", "coding", "programming", "sql", "excel",
#     "knowledge", "skill", "technical",
# }


# def _infer_test_type(item: dict) -> str:
#     """Return 'P', 'A', 'K', or 'S' based on item content and keys field."""
#     blob = (
#         item.get("name", "") + " "
#         + item.get("description", "") + " "
#         + " ".join(item.get("keys", []))
#     ).lower()

#     if any(k in blob for k in _PERSONALITY_KEYWORDS):
#         return "P"
#     if any(k in blob for k in _COGNITIVE_KEYWORDS):
#         return "A"
#     if any(k in blob for k in _SKILL_KEYWORDS):
#         return "K"
#     return "S"  # simulation / situational


# # ---------------------------------------------------------------------------
# # Query-intent detection
# # ---------------------------------------------------------------------------
# def detect_personality_need(query: str) -> bool:
#     keywords = {
#         "stakeholder", "communication", "leadership", "client",
#         "teamwork", "collaboration", "manager", "behavior", "personality",
#         "interpersonal", "emotional",
#     }
#     return any(k in query.lower() for k in keywords)


# def detect_cognitive_need(query: str) -> bool:
#     keywords = {
#         "problem solving", "analytical", "cognitive", "aptitude",
#         "reasoning", "numerical", "verbal", "critical",
#     }
#     return any(k in query.lower() for k in keywords)


# # ---------------------------------------------------------------------------
# # Core retrieval
# # ---------------------------------------------------------------------------
# def semantic_search(query: str, top_k: int = 15) -> list:
#     """Delegate to retrieval.py — single FAISS index load."""
#     return _semantic_search(query, top_k=top_k)


# def recommend_assessments(query: str) -> list:
#     """
#     Return 1-10 catalog assessments for *query*.

#     Strategy:
#     1. Semantic search for top candidates.
#     2. Infer test_type for each candidate and append with correct metadata.
#     3. If personality / cognitive signals exist in the query, ensure at
#        least one item of that type is included from the full catalog.
#     """
#     catalog = get_catalog()
#     semantic_results = semantic_search(query)

#     added: set = set()
#     recommendations: list = []

#     # --- Pass 1: semantic results (preserves ranking) ---
#     for item in semantic_results:
#         if len(recommendations) >= 10:
#             break
#         name = item.get("name", "")
#         if not name or name in added:
#             continue

#         added.add(name)
#         recommendations.append({
#             "name": name,
#             "url": item.get("link", ""),
#             "test_type": _infer_test_type(item),
#         })

#     # --- Pass 2: ensure personality coverage ---
#     if detect_personality_need(query):
#         for item in catalog:
#             if len(recommendations) >= 10:
#                 break
#             name = item.get("name", "")
#             if not name or name in added:
#                 continue
#             blob = (name + " " + item.get("description", "")).lower()
#             if any(k in blob for k in _PERSONALITY_KEYWORDS):
#                 added.add(name)
#                 recommendations.append({
#                     "name": name,
#                     "url": item.get("link", ""),
#                     "test_type": "P",
#                 })

#     # --- Pass 3: ensure cognitive coverage ---
#     if detect_cognitive_need(query):
#         for item in catalog:
#             if len(recommendations) >= 10:
#                 break
#             name = item.get("name", "")
#             if not name or name in added:
#                 continue
#             blob = (name + " " + item.get("description", "")).lower()
#             if any(k in blob for k in _COGNITIVE_KEYWORDS):
#                 added.add(name)
#                 recommendations.append({
#                     "name": name,
#                     "url": item.get("link", ""),
#                     "test_type": "A",
#                 })

#     return recommendations[:10]




"""
Retrieval + ranking for SHL assessments.

Strategy:
1. Split the conversation into requirement facets so no single repeated
   term (e.g. "Java" said 4x) dominates the top-10 and crowds out other
   named requirements (SQL, Spring, Docker...).
2. Anchor every facet after the first to the first facet's text before
   embedding. Without this, a fragment like "OK with adding a
   simulation" — split away from the earlier sentence that said "screen
   admin assistants for Excel and Word" — loses its domain context
   entirely and semantically drifts toward ANY simulation product in the
   catalog (Sales Phone Simulation, Accounts Receivable Simulation...)
   instead of an Excel/Word-relevant one.
3. Detect a "level" (Entry/Advanced/etc) from the WHOLE conversation, not
   a single facet — level words often land in a separate clause from the
   skill name itself.
4. Per facet, run semantic search, then rerank that facet's own
   candidates using the global level — this nudges
   "Core Java (Advanced Level)" above "Core Java (Entry Level)" WITHOUT
   pulling in unrelated items from the whole catalog.
5. Round-robin merge across facets so no facet's neighbors dominate.
6. Coverage guarantees for personality / cognitive signals.
"""

import re

from app.catalog_loader import get_catalog
from app.retrieval import semantic_search as _semantic_search


# ---------------------------------------------------------------------------
# Test-type inference — grounded in catalog metadata, not text guessing
# ---------------------------------------------------------------------------
_KEY_TO_TYPECODE = {
    "Ability & Aptitude": "A",
    "Biodata & Situational Judgment": "B",
    "Competencies": "C",
    "Knowledge & Skills": "K",
    "Personality & Behavior": "P",
    "Simulations": "S",
    "Development & 360": "C",
    "Assessment Exercises": "S",
}
_PERSONALITY_KEYS = {"Personality & Behavior"}
_COGNITIVE_KEYS = {"Ability & Aptitude"}


def _infer_test_type(item: dict) -> str:
    for k in item.get("keys", []):
        if k in _KEY_TO_TYPECODE:
            return _KEY_TO_TYPECODE[k]
    return "S"


def _has_personality_key(item: dict) -> bool:
    return any(k in _PERSONALITY_KEYS for k in item.get("keys", []))


def _has_cognitive_key(item: dict) -> bool:
    return any(k in _COGNITIVE_KEYS for k in item.get("keys", []))


# ---------------------------------------------------------------------------
# Query-intent detection
# ---------------------------------------------------------------------------
def detect_personality_need(query: str) -> bool:
    keywords = {
        "stakeholder", "communication", "leadership", "client",
        "teamwork", "collaboration", "manager", "behavior", "personality",
        "interpersonal", "emotional", "lead", "senior", "director",
        "executive", "ic", "individual contributor", "manage",
    }
    return any(k in query.lower() for k in keywords)


def detect_cognitive_need(query: str) -> bool:
    keywords = {
        "problem solving", "analytical", "cognitive", "aptitude",
        "reasoning", "numerical", "verbal", "critical",
    }
    return any(k in query.lower() for k in keywords)


# ---------------------------------------------------------------------------
# Facet splitting
# ---------------------------------------------------------------------------
_STOPWORDS = {
    "the", "a", "an", "we", "our", "they", "them", "it", "is", "are",
    "for", "to", "on", "in", "of", "with", "that", "this", "as", "be",
}


def _split_into_facets(query: str) -> list:
    raw_parts = re.split(r"[.;,]|(?:\band\b)|(?:\balso\b)|(?:\badd\b)", query, flags=re.I)
    facets = []
    for p in raw_parts:
        p = p.strip()
        if len(p) < 3:
            continue
        words = [w for w in p.lower().split() if w not in _STOPWORDS]
        if len(words) == 0:
            continue
        facets.append(p)
    return facets if facets else [query]


def _anchor_facets(facets: list) -> list:
    """
    Prepend the first facet's text to every later facet before embedding.
    The first facet is usually where the role/domain context is
    established ("screen admin assistants for Excel and Word"); later
    facets are often short follow-up fragments ("adding a simulation",
    "the advanced level") that mean nothing in isolation. Anchoring keeps
    them grounded in the original domain instead of drifting toward
    whatever the fragment's bare words happen to be nearest to.
    """
    if len(facets) <= 1:
        return facets
    anchor = facets[0]
    anchored = [facets[0]]
    for f in facets[1:]:
        anchored.append(f"{anchor} {f}")
    return anchored


# ---------------------------------------------------------------------------
# Level detection / reranking — boosts the right product-family variant
# WITHOUT pulling in unrelated items from the full catalog.
# ---------------------------------------------------------------------------
_LEVEL_WORDS = {
    "entry": "entry", "junior": "entry", "beginner": "entry",
    "advanced": "advanced", "senior": "advanced", "expert": "advanced",
    "intermediate": "intermediate", "mid": "intermediate",
}


def _detect_level(text: str):
    """Detect a level word anywhere in text. Returns None if none found."""
    words = set(text.lower().split())
    for word, level in _LEVEL_WORDS.items():
        if word in words:
            return level
    return None


def _rerank_by_level(level, candidates: list) -> list:
    """
    Stable-sort candidates so items whose name matches the given level
    come first. `level` is detected from the WHOLE conversation (not a
    single facet) because level words often land in a separate clause
    from the skill name itself.
    """
    if not level:
        return candidates

    def score(item: dict) -> int:
        name = item.get("name", "").lower()
        item_level = None
        for word, lvl in _LEVEL_WORDS.items():
            if word in name:
                item_level = lvl
                break
        if item_level == level:
            return 0   # best
        if item_level is None:
            return 1   # neutral, no level stated
        return 2       # conflicting level, push down

    return sorted(candidates, key=score)


# ---------------------------------------------------------------------------
# Core retrieval
# ---------------------------------------------------------------------------
def semantic_search(query: str, top_k: int = 15) -> list:
    return _semantic_search(query, top_k=top_k)


def recommend_assessments(query: str) -> list:
    """
    Return 1-10 catalog assessments for *query*.
    """
    catalog = get_catalog()
    raw_facets = _split_into_facets(query)
    facets = _anchor_facets(raw_facets)
    global_level = _detect_level(query)  # detect once, across whole conversation

    added: set = set()
    recommendations: list = []

    # --- Pass 1: semantic search per (anchored) facet, reranked by level, merged round-robin ---
    per_facet_results = []
    for facet in facets:
        results = semantic_search(facet, top_k=6)
        results = _rerank_by_level(global_level, results)
        per_facet_results.append(results)

    max_len = max((len(r) for r in per_facet_results), default=0)
    for rank in range(max_len):
        if len(recommendations) >= 10:
            break
        for results in per_facet_results:
            if len(recommendations) >= 10:
                break
            if rank >= len(results):
                continue
            item = results[rank]
            name = item.get("name", "")
            if not name or name in added:
                continue
            added.add(name)
            recommendations.append({
                "name": name,
                "url": item.get("link", ""),
                "test_type": _infer_test_type(item),
            })

    # --- Pass 2: ensure personality coverage ---
    if detect_personality_need(query):
        for item in catalog:
            if len(recommendations) >= 10:
                break
            name = item.get("name", "")
            if not name or name in added:
                continue
            if _has_personality_key(item):
                added.add(name)
                recommendations.append({
                    "name": name,
                    "url": item.get("link", ""),
                    "test_type": "P",
                })

    # --- Pass 3: ensure cognitive coverage ---
    if detect_cognitive_need(query):
        for item in catalog:
            if len(recommendations) >= 10:
                break
            name = item.get("name", "")
            if not name or name in added:
                continue
            if _has_cognitive_key(item):
                added.add(name)
                recommendations.append({
                    "name": name,
                    "url": item.get("link", ""),
                    "test_type": "A",
                })

    return recommendations[:10]