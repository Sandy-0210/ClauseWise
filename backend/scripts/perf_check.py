"""
Step 8.9 — light performance check against the RUNNING stack (API, worker, MySQL, ChromaDB, Ollama), on the
targets in NFR-4 (docs/requirements.md):

    1. A 20-page text PDF finishes processing in < 60 s       (time per stage, from the status endpoint)
    2. Non-AI API calls answer in < 300 ms at p95, locally     (each endpoint called many times, timed by the client)
    3. A chat answer begins in < 5 s                           (time to the first streamed word, llama3)

Run from the backend folder, with everything running (README):
    .venv/bin/python -m scripts.perf_check [--requests 50] [--questions 6]

It makes a throw-away account (1 of the 5 sign-ups an hour, step 8.6), uploads a 20-page PDF built in memory from the
sample contracts' text, measures, and deletes the account again — also when something fails. Nothing is written to
the repository; the results are printed as Markdown.
"""

import argparse
import secrets
import statistics
import time
from contextlib import suppress

import httpx

from scripts.make_samples import EMPLOYMENT, NDA, RENTAL, SERVICE, write_contract

PAGES = 20


def twenty_page_pdf() -> bytes:
    """One long service agreement: the service sample, then schedules made of the other samples' clauses, until the
    20th page. Real sentences (so extraction, chunking, embeddings and the analysis have real work), all fictional."""
    pdf, _ = write_contract(SERVICE)
    schedule = 0
    while pdf.page_no() < PAGES:
        for source in (RENTAL, NDA, EMPLOYMENT, SERVICE):
            for heading, paragraphs in source["sections"]:
                if pdf.page_no() >= PAGES:
                    break
                schedule += 1
                pdf.ln(2)
                pdf.set_font("Helvetica", "B", 11)
                pdf.cell(0, 7, f"SCHEDULE {schedule} - {heading.split('. ', 1)[-1]}", new_x="LMARGIN", new_y="NEXT")
                pdf.set_font("Helvetica", "", 11)
                for paragraph in paragraphs:
                    pdf.multi_cell(0, 6, paragraph, new_x="LMARGIN", new_y="NEXT")
                    pdf.ln(1.5)
    pdf.alias_nb_pages()
    return bytes(pdf.output())


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(p / 100 * len(ordered) + 0.5) - 1))]  # nearest-rank


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--api", default="http://127.0.0.1:8000/api/v1")
    parser.add_argument("--requests", type=int, default=50, help="calls per endpoint")
    parser.add_argument("--questions", type=int, default=6, help="chat questions")
    args = parser.parse_args()

    client = httpx.Client(base_url=args.api, timeout=120)
    email = f"perf-{secrets.token_hex(4)}@example.com"
    password = f"Perf-{secrets.token_urlsafe(12)}-1"
    client.post("/auth/register", json={"full_name": "Perf Check", "email": email, "password": password}).raise_for_status()
    token = client.post("/auth/login", json={"email": email, "password": password}).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    try:
        run(client, args)
    finally:
        client.request("DELETE", "/users/me", json={"confirm_email": email, "password": password})
        print("\n(The throw-away account was deleted.)")


def run(client: httpx.Client, args: argparse.Namespace) -> None:
    # ---------- 1. processing a 20-page PDF ----------
    data = twenty_page_pdf()
    started = time.perf_counter()
    accepted = client.post("/documents/upload", files={"file": ("perf-20-pages.pdf", data, "application/pdf")},
                           data={"title": "Performance check (20 pages)", "contract_type": "service"})
    accepted.raise_for_status()
    upload_s = time.perf_counter() - started
    document_id, contract_id = accepted.json()["document_id"], accepted.json()["contract_id"]
    first_seen: dict[str, float] = {}
    while True:
        status = client.get(f"/documents/{document_id}/status").json()
        first_seen.setdefault(status["status"], time.perf_counter() - started)
        if status["status"] in ("completed", "failed"):
            break
        if time.perf_counter() - started > 600:
            raise SystemExit("Not processed within 10 minutes — is the worker running?")
        time.sleep(0.25)
    if status["status"] == "failed":
        raise SystemExit(f"Processing failed: {status['error_message']}")
    document = client.get(f"/documents/{document_id}").json()
    total = first_seen["completed"]
    order = ["uploaded", "extracting", "chunking", "embedding", "analyzing", "completed"]
    seen = [s for s in order if s in first_seen]
    print(f"## 1. Processing a {document['page_count']}-page text PDF ({len(data) // 1024} KB)\n")
    print("| Stage | Took |\n|---|---|")
    print(f"| upload (request) | {upload_s:.2f} s |")
    for stage, after in zip(seen, seen[1:], strict=False):
        print(f"| {stage} | {first_seen[after] - first_seen[stage]:.1f} s |")
    print(f"| **total, upload → completed** | **{total:.1f} s** (target < 60 s: {'✅' if total < 60 else '❌'}) |")
    print("\n(Times are when the status endpoint first showed each stage, polled every 0.25 s; a stage shorter than that may"
          " not appear.)\n")

    # ---------- 2. API latency ----------
    clause_id = client.get(f"/contracts/{contract_id}/clauses").json()[0]["id"]
    endpoints = [
        "/auth/me", "/dashboard", "/contracts", f"/contracts/{contract_id}", f"/contracts/{contract_id}/clauses",
        f"/clauses/{clause_id}", "/documents", f"/documents/{document_id}", f"/documents/{document_id}/pages/1",
        f"/documents/{document_id}/chunks", "/risks", "/risks/summary", "/reminders", "/reminders/badge",
        "/chat/sessions", "/reports", "/users/me/settings", "/users/me/sessions",
    ]
    print(f"## 2. API response times ({args.requests} calls each, after 3 warm-up calls; timed by the client over HTTP)\n")
    print("| Endpoint | median | p95 | slowest |\n|---|---|---|---|")
    everything: list[float] = []
    for path in [*endpoints, "/contracts/search/semantic?q=automatic+renewal"]:
        for _ in range(3):
            client.get(path).raise_for_status()
        times = []
        for _ in range(args.requests):
            t = time.perf_counter()
            client.get(path).raise_for_status()
            times.append((time.perf_counter() - t) * 1000)
        if "semantic" not in path:
            everything += times
        label = path.replace(str(contract_id), "{id}").replace(str(document_id), "{id}").replace(str(clause_id), "{id}")
        note = " (embeds the question: an AI model, not counted below)" if "semantic" in path else ""
        print(f"| `GET {label}`{note} | {statistics.median(times):.0f} ms | {percentile(times, 95):.0f} ms | {max(times):.0f} ms |")
    p95 = percentile(everything, 95)
    print(f"| **all non-AI calls ({len(everything)})** | **{statistics.median(everything):.0f} ms** | **{p95:.0f} ms** "
          f"(target < 300 ms: {'✅' if p95 < 300 else '❌'}) | {max(everything):.0f} ms |\n")

    # ---------- 3. time to the first word of an answer ----------
    session_id = client.post("/chat/sessions", json={"scope": "selected", "contract_ids": [contract_id]}).json()["id"]
    questions = ["What is the annual fee?", "Does the agreement renew automatically?", "How fast must urgent issues be fixed?",
                 "Is the provider's liability limited?", "Which court handles disputes?", "When are invoices due?"]
    print(f"## 3. Chat: time to the first word ({min(args.questions, len(questions))} questions, llama3, streamed)\n")
    print("| Question | First word | Whole answer |\n|---|---|---|")
    firsts = []
    for question in questions[: args.questions]:
        t = time.perf_counter()
        first = None
        with client.stream("POST", f"/chat/sessions/{session_id}/messages/stream", json={"content": question}) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if first is None and line == "event: token":
                    first = time.perf_counter() - t
                if line == "event: error":
                    raise SystemExit(f"The answer failed: {next(response.iter_lines())}")
        whole = time.perf_counter() - t
        firsts.append(first if first is not None else whole)
        print(f"| {question} | {firsts[-1]:.2f} s | {whole:.1f} s |")
    worst = max(firsts)
    print(f"| **median / slowest first word** | **{statistics.median(firsts):.2f} s / {worst:.2f} s** "
          f"(target < 5 s: {'✅' if worst < 5 else '❌'}) | |")
    with suppress(Exception):
        loaded = httpx.get("http://127.0.0.1:11434/api/ps", timeout=5).json()["models"]
        print(f"\n(Ollama had {', '.join(m['name'] for m in loaded) or 'no model'} loaded at the end.)")


if __name__ == "__main__":
    main()
