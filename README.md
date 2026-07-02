# SHL Assessment Recommender Agent

A conversational agent that turns a vague hiring need ("I'm hiring a mid-level Java developer") into a grounded shortlist of SHL Individual Test Solutions — through dialogue, not keyword search.

Built for the SHL Labs AI Intern take-home assignment.

**Live API:** `https://shl-agent-lrl8.onrender.com`
- `GET /health` → `{"status": "ok"}`
- `POST /chat` → conversational recommendation endpoint

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [How It Works](#how-it-works)
- [API Specification](#api-specification)
- [Setup & Local Development](#setup--local-development)
- [Deployment](#deployment)
- [Design Decisions](#design-decisions)
- [Known Limitations](#known-limitations)

---

## Overview

Hiring managers rarely know the exact name of the SHL assessment they need — they describe a role in plain language instead. This agent:

- **Clarifies** vague requests before committing to a shortlist
- **Recommends** 1–10 assessments from the real SHL catalog, with names, URLs, and test types
- **Refines** the shortlist when the user adds or changes constraints mid-conversation
- **Compares** assessments using catalog data, not model priors
- **Stays in scope** — refuses off-topic, legal, or prompt-injection requests, and never returns a URL that isn't in the scraped catalog

The service is stateless: every `POST /chat` call includes the full conversation history, and no per-conversation state is stored server-side.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                            Client / Evaluator                        │
│                    (sends full message history each call)            │
└───────────────────────────────┬───────────────────────────────────────┘
                                 │  POST /chat  { messages: [...] }
                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│                         FastAPI (app/main.py)                        │
│  - lifespan startup hook -> warmup() runs AFTER port opens           │
│  - GET /health                                                       │
│  - POST /chat  ──────────────► app/routes.py                         │
└───────────────────────────────┬───────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    Conversation Engine (conversation_engine.py)      │
│                                                                       │
│  1. Parse incoming message history                                   │
│  2. Decide intent: CLARIFY / RETRIEVE / REFINE / COMPARE / REFUSE    │
│  3. If retrieval needed → call retrieval.semantic_search()           │
│  4. Build grounded prompt (catalog context + history) → call LLM     │
│  5. Deterministic guard: reconcile LLM reply text against the        │
│     structural decision (recommendations / end_of_conversation)      │
│  6. Return schema-valid response                                     │
└───────────┬───────────────────────────────────────────┬───────────────┘
            ▼                                            ▼
┌───────────────────────────┐              ┌───────────────────────────┐
│   Retrieval (retrieval.py) │              │     LLM (Groq API)         │
│                             │              │  llama-3.3-70b-versatile   │
│  - SentenceTransformer      │              │                             │
│    (all-MiniLM-L6-v2)       │              │  - Generates reply text     │
│  - FAISS index (cosine sim) │              │  - Grounded strictly on     │
│  - metadata.pkl (catalog)   │              │    retrieved catalog chunks │
│  - Lazy-loaded via warmup() │              │  - System prompt enforces    │
│    at FastAPI startup       │              │    scope + refusal rules    │
└───────────┬─────────────────┘              └───────────────────────────┘
            ▼
┌─────────────────────────────────────────────────────────────────────┐
│                     Embeddings store (embeddings/)                   │
│              faiss.index  +  metadata.pkl                            │
│         (built once offline by the scraper, committed to repo)       │
└─────────────────────────────────────────────────────────────────────┘
            ▲
            │  built offline, not at request time
┌─────────────────────────────────────────────────────────────────────┐
│                  Scraper (scripts/scrape_catalog.py)                 │
│   https://www.shl.com/solutions/products/product-catalog/            │
│   → Individual Test Solutions only                                   │
│   → name, url, test_type, description                                │
└─────────────────────────────────────────────────────────────────────┘
```

### Request lifecycle for `POST /chat`

```
messages[] ──► intent classification ──┬─► vague / insufficient context
                                        │      └─► CLARIFY: ask a question,
                                        │          recommendations = []
                                        │
                                        ├─► enough context to act
                                        │      └─► RETRIEVE: FAISS top-K over
                                        │          catalog embeddings
                                        │          └─► LLM writes grounded reply
                                        │              + structured shortlist
                                        │
                                        ├─► user adds/changes a constraint
                                        │      └─► REFINE: re-run retrieval with
                                        │          merged constraints, update
                                        │          (not replace) shortlist
                                        │
                                        ├─► "difference between X and Y"
                                        │      └─► COMPARE: pull both items'
                                        │          catalog metadata, answer
                                        │          only from that data
                                        │
                                        └─► off-topic / legal / injection
                                               └─► REFUSE: fixed refusal reply,
                                                   recommendations = []
```

---

## Project Structure

```
shl_agent/
├── app/
│   ├── main.py               # FastAPI app, lifespan startup (warmup), routes mount
│   ├── routes.py             # /health and /chat route handlers
│   ├── conversation_engine.py# Core orchestration: intent → retrieve → LLM → guard
│   ├── retrieval.py          # SentenceTransformer + FAISS semantic search (lazy-loaded)
│   ├── prompt_templates.py   # System prompt, scope rules, response formatting
│   └── schemas.py            # Pydantic models for request/response
├── embeddings/
│   ├── faiss.index           # Prebuilt FAISS index over catalog entries
│   └── metadata.pkl          # Catalog metadata aligned to index positions
├── scripts/
│   └── scrape_catalog.py     # One-time scraper for the SHL product catalog
├── requirements.txt
└── README.md
```

*(Adjust file names above if your actual repo differs slightly — this reflects the structure referenced during development.)*

---

## How It Works

### 1. Catalog ingestion (offline, one-time)
`scripts/scrape_catalog.py` scrapes the SHL product catalog, filtered to **Individual Test Solutions** (Pre-packaged Job Solutions are excluded per spec). Each entry stores `name`, `url`, `test_type`, and a description used for embedding. Embeddings are precomputed with `all-MiniLM-L6-v2` and written to a FAISS index (`embeddings/faiss.index`) alongside `metadata.pkl`, so the deployed service never re-scrapes at runtime.

### 2. Lazy model loading (`retrieval.py`)
The embedding model, FAISS index, and metadata used to load at **module import time**, which delayed uvicorn's port binding long enough for Render's port scanner to time out on slow/free-tier CPUs. This is fixed by deferring all loading into a `warmup()` function, called from FastAPI's `lifespan` startup event — which runs *after* uvicorn has already opened the listening socket. Render sees the service as "up" immediately; actual `/chat` requests still wait until `warmup()` completes.

### 3. Conversation engine
For every `POST /chat` call:
1. The full message history is parsed to determine whether the agent has enough context to recommend.
2. If not, it asks a targeted clarifying question (`recommendations: []`).
3. If it does, it runs semantic search over the catalog and asks the LLM (Groq, `llama-3.3-70b-versatile`) to write a reply *grounded only in retrieved catalog entries*.
4. **Deterministic coherence guard:** because LLM instruction-following isn't 100% reliable, once the code has structurally committed to a shortlist (`recommendations` non-empty), the engine checks the LLM's reply text for a trailing question mark. If the model contradicts itself — e.g., asking a follow-up question after already returning a shortlist — the reply text is discarded and replaced with a deterministic fallback message, so `reply` and `recommendations`/`end_of_conversation` never contradict each other.
5. Refinement requests re-run retrieval with merged constraints and **update** the existing shortlist rather than resetting the conversation.
6. Comparison requests pull the relevant catalog entries directly and answer only from that data.
7. Off-topic, legal-advice, or prompt-injection attempts are refused with `recommendations: []`.

### 4. Scope & grounding
The system prompt explicitly restricts the agent to SHL assessment topics and instructs it to never fabricate a URL. Every URL returned is looked up from the scraped catalog, never generated by the LLM.

---

## API Specification

### `GET /health`
```json
{ "status": "ok" }
```
Returns HTTP 200. First call after a cold start may take up to ~2 minutes on free-tier hosting.

### `POST /chat`

**Request**
```json
{
  "messages": [
    {"role": "user", "content": "Hiring a Java developer who works with stakeholders"},
    {"role": "assistant", "content": "Sure. What is seniority level?"},
    {"role": "user", "content": "Mid-level, around 4 years"}
  ]
}
```

**Response**
```json
{
  "reply": "Got it. Here are 5 assessments that fit a mid-level Java dev with stakeholder needs.",
  "recommendations": [
    {"name": "Java 8 (New)", "url": "https://www.shl.com/...", "test_type": "K"},
    {"name": "OPQ32r", "url": "https://www.shl.com/...", "test_type": "P"}
  ],
  "end_of_conversation": false
}
```

- `recommendations` is `[]` while clarifying or refusing; 1–10 items once committed.
- `end_of_conversation` is `true` only when the agent considers the task complete.
- The API is stateless — the caller resends the full history on every turn.
- Conversations are capped at 8 turns; each call is expected to complete within 30 seconds.

---

## Setup & Local Development

```bash
git clone https://github.com/Shrutakeerti/shl_agent.git
cd shl_agent

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

Set required environment variables (e.g. in a `.env` file):

```
GROQ_API_KEY=your_key_here
```

Run locally:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Test:

```bash
curl http://localhost:8000/health

curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hiring a mid-level Java developer who works with stakeholders"}]}'
```

(Optional) run the Streamlit demo UI, if included, for manual/local testing — this is a convenience layer only and is not part of the graded API surface:

```bash
streamlit run streamlit_app.py
```

---

## Deployment

Deployed on **Render** (free tier, single web service):

- Build: standard `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- The FastAPI `lifespan` startup hook loads the embedding model and FAISS index *after* the port is bound, avoiding Render's "no open ports detected" failure on slow cold starts.

---

## Design Decisions

- **Retrieval:** FAISS + `all-MiniLM-L6-v2` sentence embeddings over the scraped catalog, chosen for a free, self-hosted, low-latency vector search that avoids external vector-DB dependencies.
- **LLM:** Groq-hosted `llama-3.3-70b-versatile` for fast, free-tier inference within the 30-second per-call budget.
- **Statelessness:** all state lives in the client-supplied `messages` array, per spec — no session store, no database.
- **Coherence over eloquence:** a deterministic guard reconciles the LLM's free-text reply with the structural decision (`recommendations`, `end_of_conversation`) so the two can never contradict each other, even when the LLM doesn't perfectly follow its system prompt.
- **Catalog-only grounding:** URLs and assessment names are never generated by the LLM — they're looked up from `metadata.pkl`, eliminating hallucinated links.

## Known Limitations

- Retrieval quality depends on the scraped catalog's description text; sparse descriptions can reduce Recall@K for niche queries.
- Smaller/free-tier LLMs occasionally violate prompt instructions (e.g., asking a question after committing a shortlist); the deterministic reply guard mitigates but doesn't eliminate all such cases.
- Free-tier hosting (Render) has cold-start latency; the first `/health` call after inactivity can take up to ~2 minutes.
