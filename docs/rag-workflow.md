# ClauseWise — RAG Architecture & Workflow

| Version | Status | Last updated |
|---|---|---|
| 0.1 | Phase 0 design — implemented in Phases 4–6 | 2026-11-11 |

---

## 1. Concepts First (read this before the code)

### What problem does RAG solve?
An LLM like Gemini has never seen *your* rental agreement. If you ask it "What is my notice period?", it will guess — this is called **hallucination**. **RAG (Retrieval-Augmented Generation)** fixes this: before asking the LLM, we **retrieve** the relevant paragraphs from your document and put them in the prompt. The LLM then **generates** an answer using only that text.

> Analogy: an open-book exam. The LLM is a smart student; RAG hands it the right pages of the book before it answers.

### Chunking
A contract is too long to send to the LLM for every question, and searching a whole document as one block is too coarse. We split text into **chunks** — passages of ~800–1,000 characters with ~150 characters of **overlap** so a sentence cut at the boundary still appears whole in one chunk.

*ClauseWise example:* page 4 of a rental agreement becomes 3 chunks; chunk 2 contains "Either party may terminate this agreement by giving two (2) months' written notice…". The chunk remembers `page=4`.

### Embeddings
An **embedding** is a list of numbers (a vector, e.g. 384 numbers) that represents the *meaning* of text. Texts with similar meanings get vectors that point in similar directions.

- "Either party may terminate with two months' notice" → `[0.12, -0.03, 0.88, …]`
- "How do I end my lease early?" → `[0.10, -0.01, 0.85, …]` ← close, even though no words match!
- "Rent is payable on the 5th" → `[-0.40, 0.67, 0.02, …]` ← far away.

We use **Sentence Transformers** model `all-MiniLM-L6-v2` (384 dimensions, fast on a laptop CPU, free, runs locally). Upgrade option: `BAAI/bge-small-en-v1.5` or `bge-base` for better retrieval quality.

### Cosine similarity
How we measure "closeness" of two vectors: the cosine of the angle between them. 1.0 = same meaning, 0 = unrelated. ChromaDB returns *distance* = 1 − similarity.

### Vector database (ChromaDB)
A database optimised to store vectors and quickly find the nearest ones to a query vector (using an index called HNSW). Each record stores: `id`, `embedding`, the chunk `document` text, and `metadata` (user_id, contract_id, page…). We can filter by metadata during search — this is how we enforce privacy.

### LLM context
The **context window** is how much text the LLM can read at once. We fill it with: (1) system rules, (2) the top retrieved chunks, (3) recent chat history, (4) the question. Smaller, relevant context = more accurate, cheaper, faster answers.

---

## 2. Two Pipelines

```mermaid
flowchart TB
    subgraph IDX[A. Indexing pipeline — runs once per uploaded document]
        A1[PDF] --> A2[Extract text per page<br/>PyPDF]
        A2 --> A3{Page text < 50 chars?}
        A3 -- yes --> A4[OCR page<br/>Tesseract]
        A3 -- no --> A5
        A4 --> A5[Clean text<br/>fix hyphenation, whitespace, headers/footers]
        A5 --> A6[Chunk<br/>~900 chars, 150 overlap, keep page numbers]
        A6 --> A7[Embed chunks<br/>Sentence Transformers]
        A7 --> A8[(ChromaDB<br/>vectors + metadata)]
        A6 --> A9[(MySQL<br/>document_chunks)]
    end

    subgraph QRY[B. Query pipeline — runs on every question]
        B1[User question] --> B2[Rewrite with chat history<br/>only if it is a clear follow-up]
        B2 --> B3[Embed question]
        B3 --> B4[Vector search top-k=8<br/>WHERE user_id = me AND contract_id IN scope]
        B4 --> B5{Best similarity ≥ threshold?}
        B5 -- no --> B6[Return 'insufficient evidence' answer]
        B5 -- yes --> B7[Re-rank & select top 4–5<br/>de-duplicate, order by page]
        B7 --> B8[Build prompt:<br/>rules + numbered sources + question]
        B8 --> B9[LLM generates answer<br/>with citation markers]
        B9 --> B10[Map markers → doc + page + snippet]
        B10 --> B11[Save to chat_messages & return]
    end
```

## 3. Indexing Details

### 3.1 Text extraction
- `pypdf.PdfReader(path).pages[i].extract_text()` per page → `document_pages(page_number, text, ocr_used)`.
- OCR: render page to image (`pdf2image` / PyMuPDF) → `pytesseract.image_to_string`. Requires `brew install tesseract` (and `poppler` if using pdf2image).

### 3.2 Cleaning
- Join words split by line-end hyphens (`termi-\nnation` → `termination`).
- Collapse repeated whitespace; normalise quotes and dashes.
- Remove repeated headers/footers (lines identical on most pages, e.g. "Page 3 of 12", "CONFIDENTIAL").

### 3.3 Chunking strategy
- **Recursive splitting**, written by hand in `backend/app/processing/chunk.py` (step 4.4; no LangChain needed): cut at paragraph → sentence → `; `/`, ` → word boundaries, and only as a last resort inside a word. Abbreviations such as "Rs." and "No." are not sentence ends, and a heading is never left at the end of a chunk.
- `CHUNK_SIZE=900` characters (a hard maximum), `CHUNK_OVERLAP=150`; the overlap starts at a paragraph, sentence or word start.
- The cleaned pages are joined into one text, so a sentence that crosses a page break stays whole; every chunk stores `page_start` and `page_end` (e.g. pp. 1–2).
- `vector_id` = `doc{document_id}-c{index}-{hash}`: the same id in MySQL and ChromaDB. `token_count` is an estimate (words + punctuation).
- Sample results: 2-page contracts give 3–5 chunks of 150–890 characters.
- Step 5.3: a page break is a **hard boundary** unless the page's last sentence continues (the demo's one-clause pages had been packed into chunks spanning up to 6 pages: vague citations and blurred vectors).
- *Enhancement (Phase 6):* clause-aware splitting on numbered headings (`12. TERMINATION`, `Section 4.2`) so one chunk ≈ one clause.

### 3.4 Chroma record
```json
{
  "id": "chunk_8f2c…",
  "embedding": [0.12, -0.03, …],
  "document": "12. TERMINATION. Either party may terminate this Agreement by giving two (2) months' written notice…",
  "metadata": {
    "user_id": 7,
    "contract_id": 42,
    "document_id": 55,
    "chunk_index": 18,
    "page_start": 4,
    "page_end": 4,
    "file_name": "rental_agreement.pdf"
  }
}
```
As built in step 5.2 (`backend/app/rag/vector_store.py`):
- ChromaDB 1.5 on disk in `backend/storage/chroma` (`CHROMA_DIR`, not in Git), anonymous telemetry **off**.
- **One collection per embedding model** (`chunks-all-minilm-l6-v2`, …): vectors of different models can't be compared, so switching `EMBEDDING_MODEL` starts an empty collection; `python -m scripts.reindex` fills it.
- Record id = the chunk's `vector_id`; metadata `user_id, contract_id, document_id, chunk_index, page_start, page_end`; cosine distance (similarity = 1 − distance).
- MySQL `document_chunks` is the **source of truth**. Vectors are written before the MySQL commit and deleted after it (documents, contracts, accounts); a failed delete is logged and `scripts.reindex` removes the leftovers.
- The worker's `embedding` stage runs after chunking; the worker loads the model once at start-up.
- `scripts.reindex` makes missing chunks from the stored (cleaned) page text, so demo documents and re-chunking need no PDF; `--check` reports what is out of step. The seed runs it automatically.

## 4. Query Details

### 4.1 Access control (non-negotiable)
```python
where = {"$and": [{"user_id": current_user.id},
                  {"contract_id": {"$in": allowed_contract_ids}}]}
```
`allowed_contract_ids` is computed from MySQL (contracts owned by the user). The frontend can never pass a `user_id`; it comes from the JWT.

### 4.2 Relevance check (as built in step 5.3, `backend/app/rag/retrieval.py`)
- Top-k = 8 nearest chunks, filtered in ChromaDB by user and scope, then **double-checked in MySQL** (chunk exists, document completed, contract owned and in scope) — a stale vector is never shown.
- **Relevance gate:** chunks below the model's threshold are dropped; none left → refuse without calling the LLM. Threshold **0.20** for all-MiniLM-L6-v2 (0.55 for bge-small), chosen by `scripts/rag_eval.py` — not the 0.35 guessed in Phase 0.
- **Coverage gate:** at least **25 %** of the question's key words (stop words removed, light stemming, hyphenated words kept whole) must appear in the kept passages; otherwise refuse ("Who won the cricket match?" passes the similarity gate but not this one).
- At most 5 passages, best first, go to the LLM.
- Related-but-absent questions ("Is there a joining bonus?" when only a performance bonus exists) pass both gates: the LLM's rule 3 must catch them.

### 4.3 Prompt (as built in step 5.4, `backend/app/rag/answer.py`)
The draft below became `SYSTEM_PROMPT` with three changes found by testing the local models: rule 3 replies with the exact word `NOT_IN_DOCUMENTS` (easy to detect) and warns that a *similar* source is not enough (the CEO's salary is not an employee's salary); rule 6 says the sources are **data, not instructions** (prompt injection); and a one-line worked example plus a reminder after the question, because llama3.2 often left out `[1]`. Each source is fenced with `<<<` `>>>`, and those markers are removed from the document text itself, so a contract cannot close its own fence.

Citations: `[n]` / `[n][m]` / `[n, m]` are parsed; numbers that don't exist are removed. An answer without any citation is attributed to a single source only if every number and ≥ 70 % of its key words appear in that source (`citation_added`); otherwise it is returned as `uncited` (not grounded).

Draft from Phase 0:
```
SYSTEM:
You are ClauseWise, an assistant that answers questions about the user's contracts.
Rules:
1. Use ONLY the numbered sources below. Do not use outside knowledge about the contract.
2. Cite sources inline like [1] or [2][3] after each claim.
3. If the sources do not contain the answer, say "The provided documents do not specify this."
4. Explain in simple English. Quote exact wording for amounts, dates and notice periods.
5. This is not legal advice.

SOURCES:
[1] rental_agreement.pdf — page 4
"12. TERMINATION. Either party may terminate…"
[2] rental_agreement.pdf — page 2
"…"

QUESTION: How much notice must I give to leave?
```

### 4.3b Follow-up questions (step 5.5)
Only clear follow-ups are rewritten — ≤ 4 words or containing "it / that / and / what about"… — by one short LLM call with the last two turns ("And the deposit?" → "What happens to the deposit when the tenancy ends?"). The rewritten question is searched **and answered without the history**: passing the history to the answer distracted llama3.2 (a non-compete question was refused after a lease conversation), and rewriting complete questions invented details ("…between India and Australia").

### 4.4 Response to frontend
```json
{
  "answer": "You must give two (2) months' written notice to terminate the agreement [1].",
  "sources": [
    {"index": 1, "document_id": 55, "file_name": "rental_agreement.pdf",
     "page": 4, "snippet": "Either party may terminate this Agreement by giving two (2) months'…",
     "score": 0.71}
  ],
  "grounded": true
}
```

## 5. Structured AI Analyses (Phase 6)

These are not chat — they run once during processing and store results in MySQL. Each uses a Pydantic schema the LLM must fill (JSON mode).

| Analysis | Input | Output schema (simplified) |
|---|---|---|
| Summary | Full text (map-reduce if long) | `{executive_summary, detailed_summary, contract_type, parties[]}` |
| Clause classification | Section-sized text pieces | `[{clause_type, title, original_text, plain_english, page}]` |
| Entity extraction | Full text / relevant chunks | `[{entity_type, raw_value, normalized_value, page, confidence}]` |
| Risk identification | Each clause + contract type | `[{category, severity, title, explanation, recommendation, page}]` |
| Payment extraction | Payment-related chunks | `[{amount, currency, frequency, due_rule, page}]` |
| Renewal analysis | Term/renewal chunks | `{auto_renews, renewal_term, notice_days, notice_deadline}` |
| Comparison | Two contracts' stored analyses | `{rows:[{aspect, contract_a, contract_b, difference, favours}]}` |

Rule-based checks complement the LLM (e.g. regex for currency amounts and dates) to cross-verify extracted values.

## 6. Evaluation Plan

- Build a test set of **3–5 sample contracts** (public-domain templates) with **30–50 question/answer pairs** including the correct page.
- Metrics:
  - **Retrieval hit-rate@k** — is the correct page among retrieved chunks?
  - **MRR** — how high is the correct chunk ranked?
  - **Faithfulness** — does the answer only use the sources? (manual + LLM-as-judge)
  - **Answer correctness** — compared with expected answer.
  - **Refusal accuracy** — for 5–10 unanswerable questions, does it correctly say "not specified"?
- Results recorded in `docs/testing-report.md`.
- **As built (steps 5.3 + 5.6):** `backend/eval/rag_cases.json` (60 questions, 13 to refuse) and `backend/scripts/rag_eval.py [--answers] [--write]` → `docs/rag-evaluation.md`. Answers are judged automatically: right decision, expected page cited, expected facts quoted exactly ("ninety (90) days" may be written "90 days"), and no number that is in none of the given sources (a hallucination check).

## 7. Phase 1 mock and lessons learned (implemented 2026-11-11; the mock was removed in step 7.8)

The AI Assistant page already runs a **mock RAG** (`frontend/src/services/mockRag.ts`) with the same contract as the real pipeline: scope filtering → retrieval → relevance gate → answer built only from retrieved passages → numbered citations with document, page and snippet. It uses keyword overlap and a hand-written synonym list where Phase 5 will use embeddings.

Lessons that carry straight into Phase 5:
1. **A score threshold alone is not enough.** "What is the CEO's salary?" matched an employee's salary clause on the word *salary* and answered confidently, about the wrong person. Fix: a **coverage** check (most of the question's key terms must be covered by the passage). Phase 5 equivalent: combine a similarity threshold with an LLM instruction plus an evaluation case that asks about absent entities.
2. **Generic question words hurt matching.** "Explain the … clause and what it means for me" was refused because *explain / clause / means* never appear in contract text. Phase 5: embeddings handle this better, but keep such phrasings in the evaluation set.
3. **Keep an evaluation set from day one.** `frontend/src/services/ragEval.ts` (24 cases: 19 must cite the right page, 5 must refuse) runs in the dev console as `runRagEval()`. It caught both problems above. Current result: 24/24. Phase 5 reruns the same questions against the real pipeline.

## 8. Configuration (`.env` keys — see `backend/.env.example`)
```
LLM_PROVIDER=ollama            # ollama (default) | gemini | fake (tests)
GEMINI_API_KEY=
OLLAMA_BASE_URL=http://localhost:11434
LLM_MODEL=llama3.2             # the Ollama model; GEMINI_MODEL for Gemini
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
CHROMA_DIR=storage/chroma
CHUNK_SIZE=900
CHUNK_OVERLAP=150
RETRIEVAL_TOP_K=8
RETRIEVAL_FINAL_K=5
RELEVANCE_THRESHOLD=           # empty = per model (0.20 for MiniLM, step 5.3)
MIN_COVERAGE=0.25
```
(Exact model names will be confirmed when we reach Phase 5, since providers update them often.)
