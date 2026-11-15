"""
Generates ClauseWise.postman_collection.json and the local environment file (in this folder).

Edit THIS file, not the JSON, then run:   python3 postman/build_collection.py
(plain Python, no packages needed). The JSON files are committed so Postman users can import them.
"""

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent


def js(code: str) -> list[str]:
    return code.strip("\n").split("\n")


def req(name, method, path, *, tests="", pre="", body=None, form=None, public=False, desc=""):
    item = {"name": name, "event": [], "request": {"method": method, "header": [], "url": "{{baseUrl}}" + path}}
    if desc:
        item["request"]["description"] = desc
    if pre:
        item["event"].append({"listen": "prerequest", "script": {"type": "text/javascript", "exec": js(pre)}})
    if tests:
        item["event"].append({"listen": "test", "script": {"type": "text/javascript", "exec": js(tests)}})
    if body is not None:
        item["request"]["header"].append({"key": "Content-Type", "value": "application/json"})
        item["request"]["body"] = {"mode": "raw", "raw": json.dumps(body, indent=2, ensure_ascii=False),
                                   "options": {"raw": {"language": "json"}}}
    if form is not None:
        item["request"]["body"] = {"mode": "formdata", "formdata": form}
    if public:
        item["request"]["auth"] = {"type": "noauth"}
    return item


def folder(name, desc, items):
    return {"name": name, "description": desc, "item": items}


def status(code):
    return f'pm.test("Status is {code}", () => pm.response.to.have.status({code}));'


def error(code, status_code):
    return f"""{status(status_code)}
pm.test("Error code is {code}", () => pm.expect(pm.response.json().error.code).to.eql("{code}"));"""


def file_part(src):
    return {"key": "file", "type": "file", "src": src}


def text_part(key, value):
    return {"key": key, "value": value, "type": "text"}


COLLECTION_TESTS = """
// Runs after EVERY request in the collection (in addition to the request's own tests).
pm.test("[every request] has an X-Request-ID header", () => pm.response.to.have.header("X-Request-ID"));
// Questions to the AI assistant and "explain again" wait for the local LLM (seconds; up to ~20 s while the model first loads).
const path = pm.request.url.getPath();
const askingTheLlm = (path.includes("/chat/sessions/") && path.includes("/messages") && !path.includes("/feedback"))
    || (path.includes("/clauses/") && path.endsWith("/explain"));
const limit = askingTheLlm ? 60000 : 2000;
pm.test(`[every request] answered in under ${limit / 1000} seconds`, () => pm.expect(pm.response.responseTime).to.be.below(limit));
if (pm.response.code >= 400) {
    pm.test("[every error] uses the standard error shape", () => {
        const e = pm.response.json().error;
        pm.expect(e.code).to.be.a("string");
        pm.expect(e.message).to.be.a("string");
    });
}
"""

health = folder("1. Health", "Is the API up and can it reach MySQL? Public — no token needed.", [
    req("Health check", "GET", "/health", public=True, tests=f"""
{status(200)}
pm.test("API and database are ok", () => {{
    const body = pm.response.json();
    pm.expect(body.status).to.eql("ok");
    pm.expect(body.database).to.eql("ok");
}});
"""),
    req("Unknown address → 404", "GET", "/does-not-exist", public=True, tests=error("NOT_FOUND", 404)),
])

auth = folder("2. Auth", "Create a throw-away account, sign in, and save the tokens automatically.", [
    req("Register", "POST", "/auth/register", public=True,
        desc="Creates a fresh account for this run. The pre-request script invents a unique email and a random test password.",
        pre="""
// A brand-new account each run, so the collection never touches the demo data.
pm.environment.set("testEmail", `postman.${Date.now()}@example.com`);
pm.environment.set("testPassword", "Pm" + Math.random().toString(36).slice(2, 10) + "7");
""",
        body={"full_name": "Postman Tester", "email": "{{testEmail}}", "password": "{{testPassword}}", "organization": "ClauseWise QA"},
        tests=f"""
{status(201)}
const user = pm.response.json();
pm.test("Returns the new user, never the password", () => {{
    pm.expect(user.email).to.eql(pm.environment.get("testEmail"));
    pm.expect(user).to.not.have.property("password");
    pm.expect(user).to.not.have.property("password_hash");
}});
pm.environment.set("userId", user.id);
"""),
    req("Register same email → 409", "POST", "/auth/register", public=True,
        body={"full_name": "Postman Tester", "email": "{{testEmail}}", "password": "{{testPassword}}"},
        tests=error("EMAIL_TAKEN", 409)),
    req("Register weak password → 422", "POST", "/auth/register", public=True,
        body={"full_name": "Postman Tester", "email": "weak.{{testEmail}}", "password": "short"},
        tests=f"""
{error("VALIDATION_ERROR", 422)}
pm.test("Details name the password field", () => {{
    const fields = pm.response.json().error.details.map(d => d.field);
    pm.expect(fields).to.include("password");
}});
"""),
    req("Login wrong password → 401", "POST", "/auth/login", public=True,
        body={"email": "{{testEmail}}", "password": "not-the-password-1"}, tests=error("INVALID_CREDENTIALS", 401)),
    req("Login", "POST", "/auth/login", public=True,
        desc="Saves accessToken and refreshToken into the environment. Every later request sends `Authorization: Bearer {{accessToken}}` (set once, on the collection).",
        body={"email": "{{testEmail}}", "password": "{{testPassword}}", "remember_me": False},
        tests=f"""
{status(200)}
const body = pm.response.json();
pm.test("Returns a bearer access token and a refresh token", () => {{
    pm.expect(body.token_type).to.eql("bearer");
    pm.expect(body.access_token.split(".")).to.have.length(3);  // a JWT: header.payload.signature
    pm.expect(body.expires_in).to.eql(900);                     // 15 minutes
    pm.expect(body.refresh_token).to.be.a("string");
}});
// THE IMPORTANT PART: save the tokens so every following request is signed in.
pm.environment.set("accessToken", body.access_token);
pm.environment.set("refreshToken", body.refresh_token);
"""),
    req("Me without a token → 401", "GET", "/auth/me", public=True, tests=f"""
{error("NOT_AUTHENTICATED", 401)}
pm.test("Tells the client to use a Bearer token", () => pm.response.to.have.header("WWW-Authenticate", "Bearer"));
"""),
    req("Me", "GET", "/auth/me", tests=f"""
{status(200)}
pm.test("It's the account we registered", () => pm.expect(pm.response.json().email).to.eql(pm.environment.get("testEmail")));
"""),
    req("Refresh tokens", "POST", "/auth/refresh", public=True, body={"refresh_token": "{{refreshToken}}"},
        desc="Rotation: the old refresh token stops working and a new pair is returned (and saved).",
        tests=f"""
{status(200)}
const body = pm.response.json();
pm.test("Refresh token was rotated", () => pm.expect(body.refresh_token).to.not.eql(pm.environment.get("refreshToken")));
pm.environment.set("accessToken", body.access_token);
pm.environment.set("refreshToken", body.refresh_token);
"""),
])

contracts = folder("3. Contracts", "Create, read, change, favourite, archive and restore a contract.", [
    req("Create contract", "POST", "/contracts",
        body={"title": "Postman — Website maintenance", "contract_type": "service", "counterparty": "Pixel Works LLP",
              "effective_date": "2026-11-01", "expiry_date": "2027-10-31", "notice_period_days": 30,
              "contract_value": "240000.00", "currency": "inr"},
        tests=f"""
{status(201)}
const c = pm.response.json();
pm.test("Location header points to the new contract", () => {{
    pm.expect(pm.response.headers.get("Location")).to.match(new RegExp(`/contracts/${{c.id}}$`));
}});
pm.test("Currency was normalised and money kept exact", () => {{
    pm.expect(c.currency).to.eql("INR");
    pm.expect(c.contract_value).to.eql("240000.00");  // a string: DECIMAL, never a float
}});
pm.environment.set("contractId", c.id);
"""),
    req("Create with expiry before effective → 422", "POST", "/contracts",
        body={"title": "Bad dates", "contract_type": "service", "effective_date": "2027-01-01", "expiry_date": "2026-01-01"},
        tests=f"""
{error("VALIDATION_ERROR", 422)}
pm.test("The error names expiry_date", () => pm.expect(pm.response.json().error.details[0].field).to.eql("expiry_date"));
"""),
    req("List contracts (search)", "GET", "/contracts?search=Postman&sort_by=title&order=asc&page=1&page_size=10", tests=f"""
{status(200)}
const page = pm.response.json();
pm.test("Finds our contract", () => pm.expect(page.items.map(c => c.id)).to.include(pm.environment.get("contractId")));
pm.test("Has paging info and tab counts", () => {{
    pm.expect(page).to.include.keys("total", "page", "page_size", "total_pages", "status_counts");
    pm.expect(page.page_size).to.eql(10);
}});
"""),
    req("Contract details", "GET", "/contracts/{{contractId}}", tests=f"""
{status(200)}
const d = pm.response.json();
pm.test("Has every section of the details page", () => {{
    pm.expect(d).to.include.keys("contract", "entities", "clauses", "risks", "payments", "documents", "reminders");
    pm.expect(d.contract.id).to.eql(pm.environment.get("contractId"));
}});
"""),
    req("Update contract (PATCH)", "PATCH", "/contracts/{{contractId}}", body={"notice_period_days": 60},
        desc="PATCH changes only the fields you send — the title stays as it was.",
        tests=f"""
{status(200)}
const c = pm.response.json();
pm.test("Only notice_period_days changed", () => {{
    pm.expect(c.notice_period_days).to.eql(60);
    pm.expect(c.title).to.eql("Postman — Website maintenance");
}});
"""),
    req("Toggle favourite", "POST", "/contracts/{{contractId}}/favorite", tests=f"""
{status(200)}
pm.test("Now a favourite", () => pm.expect(pm.response.json().is_favorite).to.eql(true));
"""),
    req("Archive", "POST", "/contracts/{{contractId}}/archive", tests=f"""
{status(200)}
pm.test("Status is archived", () => pm.expect(pm.response.json().status).to.eql("archived"));
"""),
    req("Restore", "POST", "/contracts/{{contractId}}/restore", tests=f"""
{status(200)}
pm.test("No longer archived", () => pm.expect(pm.response.json().status).to.not.eql("archived"));
"""),
    req("Contract that doesn't exist → 404", "GET", "/contracts/999999999", tests=error("CONTRACT_NOT_FOUND", 404)),
])

reminders = folder("4. Reminders", "A reminder's whole life: create, snooze, complete, reopen, delete, undo.", [
    req("Create reminder", "POST", "/reminders",
        pre="""
// Due in 5 days (so it shows on the badge). Dates are YYYY-MM-DD.
const due = new Date(Date.now() + 5 * 86400000);
pm.environment.set("reminderDue", due.toISOString().slice(0, 10));
""",
        body={"title": "Send renewal notice", "due_date": "{{reminderDue}}", "reminder_type": "renewal_notice",
              "priority": "high", "contract_id": "{{contractId}}"},
        tests=f"""
{status(201)}
const r = pm.response.json();
pm.test("Linked to our contract and pending", () => {{
    pm.expect(r.contract_id).to.eql(pm.environment.get("contractId"));
    pm.expect(r.contract_title).to.eql("Postman — Website maintenance");
    pm.expect(r.status).to.eql("pending");
}});
pm.environment.set("reminderId", r.id);
pm.environment.set("reminderDue", r.due_date);
"""),
    req("Badge count", "GET", "/reminders/badge", tests=f"""
{status(200)}
pm.test("Counts our reminder (due within 7 days)", () => pm.expect(pm.response.json().count).to.eql(1));
"""),
    req("Snooze 7 days", "POST", "/reminders/{{reminderId}}/snooze", body={"days": 7}, tests=f"""
{status(200)}
pm.test("Due date moved 7 days later", () => {{
    const before = new Date(pm.environment.get("reminderDue") + "T00:00:00Z");
    const after = new Date(pm.response.json().due_date + "T00:00:00Z");
    pm.expect((after - before) / 86400000).to.eql(7);
}});
"""),
    req("Complete", "POST", "/reminders/{{reminderId}}/complete", tests=f"""
{status(200)}
const r = pm.response.json();
pm.test("Marked completed with a time", () => {{
    pm.expect(r.status).to.eql("completed");
    pm.expect(r.completed_at).to.match(/Z$/);  // UTC, ISO 8601
}});
"""),
    req("Reopen", "POST", "/reminders/{{reminderId}}/reopen", tests=f"""
{status(200)}
pm.test("Pending again", () => pm.expect(pm.response.json().status).to.eql("pending"));
"""),
    req("Delete", "DELETE", "/reminders/{{reminderId}}", tests=f"""
{status(204)}
pm.test("No body", () => pm.expect(pm.response.text()).to.eql(""));
"""),
    req("List no longer shows it", "GET", "/reminders", tests=f"""
{status(200)}
pm.test("Deleted reminder is hidden", () => {{
    pm.expect(pm.response.json().map(r => r.id)).to.not.include(pm.environment.get("reminderId"));
}});
"""),
    req("Undo delete (restore)", "POST", "/reminders/{{reminderId}}/restore", tests=f"""
{status(200)}
pm.test("Back again", () => pm.expect(pm.response.json().id).to.eql(pm.environment.get("reminderId")));
"""),
])

POLL_PRE = """
// Wait a second before every poll except the first.
if (pm.environment.get("pollStarted")) { setTimeout(() => {}, 1000); } else { pm.environment.set("pollStarted", Date.now()); }
"""


def poll_until_done(name, id_var, final_tests):
    """GET status again and again (up to 4 minutes) until the worker has finished: completed or failed.
    Since 6.5 the worker also analyses each upload with the LLM: ~30–60 s per document with llama3."""
    return req(name, "GET", "/documents/{{" + id_var + "}}/status", pre=POLL_PRE,
               desc="Polls like the Upload page does, for up to 4 minutes (the analysis takes ~30–60 s per document with llama3). "
                    "Needs the worker running: `cd backend && .venv/bin/python -m app.workers.processor`.",
               tests=f"""
{status(200)}
const s = pm.response.json();
const waited = Date.now() - pm.environment.get("pollStarted");
if (!["completed", "failed"].includes(s.status) && waited < 240000) {{
    pm.execution.setNextRequest(pm.info.requestName);  // run this request again
}} else {{
    pm.environment.unset("pollStarted");
    console.log(`${{pm.info.requestName}}: ${{s.status}} after ${{Math.round(waited / 1000)}} s`);
    pm.test("The worker finished it (is the worker running?)", () => pm.expect(s.status).to.be.oneOf(["completed", "failed"]));
{final_tests}
}}
""")


documents = folder("5. Documents", "Upload real PDF files (multipart/form-data) from postman/fixtures/, then follow processing by the worker.", [
    req("Upload PDF (new contract)", "POST", "/documents/upload",
        form=[file_part("fixtures/sample-contract.pdf"), text_part("title", "Postman rental agreement"),
              text_part("contract_type", "rental")],
        desc="multipart/form-data: one part is the file, the others are ordinary form fields. Answers 202 Accepted.",
        tests=f"""
{status(202)}
const u = pm.response.json();
pm.test("Created a new contract and queued processing", () => {{
    pm.expect(u.new_contract).to.eql(true);
    pm.expect(u.status).to.eql("uploaded");
    pm.expect(u.job_id).to.be.a("number");
}});
pm.environment.set("documentId", u.document_id);
pm.environment.set("uploadedContractId", u.contract_id);
"""),
    req("Upload the same file again → 409", "POST", "/documents/upload",
        form=[file_part("fixtures/sample-contract.pdf")], tests=f"""
{error("DUPLICATE_FILE", 409)}
pm.test("Says where it was uploaded before", () => pm.expect(pm.response.json().error.message).to.include("Postman rental agreement"));
"""),
    req("Upload a text file named .pdf → 400", "POST", "/documents/upload",
        form=[file_part("fixtures/not-a-pdf.pdf")], tests=error("NOT_A_PDF", 400)),
    req("Upload new version of the contract", "POST", "/documents/upload",
        form=[file_part("fixtures/sample-contract-v2.pdf"), text_part("contract_id", "{{uploadedContractId}}")],
        tests=f"""
{status(202)}
const u = pm.response.json();
pm.test("Added to the existing contract", () => {{
    pm.expect(u.new_contract).to.eql(false);
    pm.expect(u.contract_id).to.eql(pm.environment.get("uploadedContractId"));
}});
pm.environment.set("documentV2Id", u.document_id);
"""),
    req("Processing status", "GET", "/documents/{{documentId}}/status", tests=f"""
{status(200)}
const s = pm.response.json();
pm.test("Queued, running or already done (the worker may be quick)", () => {{
    pm.expect(s.job_status).to.be.oneOf(["queued", "running", "completed"]);
    pm.expect(s.progress).to.be.within(0, 100);
    pm.expect(s).to.include.keys("page_count", "chunk_count");
}});
"""),
    req("List my documents", "GET", "/documents?sort_by=uploaded_at&order=desc", tests=f"""
{status(200)}
const page = pm.response.json();
pm.test("Both uploads are listed", () => {{
    const ids = page.items.map(d => d.id);
    pm.expect(ids).to.include(pm.environment.get("documentId"));
    pm.expect(ids).to.include(pm.environment.get("documentV2Id"));
}});
"""),
    req("Download the PDF", "GET", "/documents/{{documentId}}/file", tests=f"""
{status(200)}
pm.test("It's the PDF, sent safely", () => {{
    pm.expect(pm.response.headers.get("Content-Type")).to.eql("application/pdf");
    pm.expect(pm.response.headers.get("Content-Disposition")).to.include("filename*=UTF-8''sample-contract.pdf");
    pm.expect(pm.response.headers.get("X-Content-Type-Options")).to.eql("nosniff");
    pm.expect(pm.response.headers.get("Cache-Control")).to.include("no-store");
}});
pm.test("Starts with the PDF magic bytes", () => pm.expect(pm.response.text().slice(0, 5)).to.eql("%PDF-"));
"""),
    poll_until_done("Wait until the upload is processed", "documentId", """
    pm.test("Completed: 2 pages, 5 chunks", () => {
        pm.expect(s.status).to.eql("completed");
        pm.expect(s.progress).to.eql(100);
        pm.expect(s.page_count).to.eql(2);
        pm.expect(s.chunk_count).to.eql(5);
    });"""),
    req("Page text after processing", "GET", "/documents/{{documentId}}/pages/2", tests=f"""
{status(200)}
const p = pm.response.json();
pm.test("Clean text: the sentence from page 1 continues, no repeated header", () => {{
    pm.expect(p.text.startsWith("deducted from the security deposit.")).to.eql(true);
    pm.expect(p.text).to.not.include("SAMPLE (FICTIONAL)");
    pm.expect(p.text).to.not.include("Page 2 of 2");
}});
pm.test("Typed page: no OCR needed", () => pm.expect(p.ocr_used).to.eql(false));
"""),
    req("Chunks (what the AI assistant will search)", "GET", "/documents/{{documentId}}/chunks?page=1&page_size=20", tests=f"""
{status(200)}
const c = pm.response.json();
pm.test("5 chunks of at most 900 characters, in order", () => {{
    pm.expect(c.total).to.eql(5);
    pm.expect(c.items.map(x => x.chunk_index)).to.eql([0, 1, 2, 3, 4]);
    c.items.forEach(x => pm.expect(x.char_count).to.be.at.most(900));
}});
pm.test("The sentence across the page break is one chunk, pages 1–2", () => {{
    const across = c.items.find(x => x.content.includes("remaining lock-in months shall be deducted from the security deposit"));
    pm.expect(across.page_start).to.eql(1);
    pm.expect(across.page_end).to.eql(2);
}});
pm.test("No internal ids exposed", () => pm.expect(c.items[0]).to.not.have.property("vector_id"));
"""),
    req("Reprocess a document that didn't fail → 409", "POST", "/documents/{{documentId}}/reprocess", tests=error("NOT_FAILED", 409)),
    req("Upload a PDF with only blank pages", "POST", "/documents/upload",
        form=[file_part("fixtures/blank-pages.pdf")], tests=f"""
{status(202)}
pm.environment.set("blankDocumentId", pm.response.json().document_id);
"""),
    poll_until_done("Wait until the blank PDF fails", "blankDocumentId", """
    pm.test("Failed, with a message the user can act on", () => {
        pm.expect(s.status).to.eql("failed");
        pm.expect(s.error_message).to.be.a("string").and.not.empty;
        pm.expect(s.chunk_count).to.eql(0);
    });"""),
    req("Chunks of a failed document → 409", "GET", "/documents/{{blankDocumentId}}/chunks", tests=error("PROCESSING_FAILED", 409)),
    req("Try again (reprocess the failed document)", "POST", "/documents/{{blankDocumentId}}/reprocess", tests=f"""
{status(202)}
pm.test("Queued again", () => pm.expect(pm.response.json().status).to.eql("uploaded"));
"""),
    poll_until_done("Wait until the retry fails again", "blankDocumentId", """
    pm.test("Still no text, so it fails again", () => pm.expect(s.status).to.eql("failed"));"""),
    req("Delete the failed upload (its draft contract goes too)", "DELETE", "/documents/{{blankDocumentId}}", tests=status(204)),
    req("Delete the new version", "DELETE", "/documents/{{documentV2Id}}",
        desc="The new version was analysed last, so the contract's risks, payments and score came from it. Deleting it queues the "
             "remaining version to be analysed again (found live in 6.8: they used to stay behind).",
        tests=f"""
{status(204)}
"""),
    poll_until_done("Wait until the rental agreement is analysed again", "documentId", """
    pm.test("Completed again", () => pm.expect(s.status).to.eql("completed"));"""),
    req("The contract describes the rental agreement again", "GET", "/contracts/{{uploadedContractId}}", tests=f"""
{status(200)}
const d = pm.response.json();
pm.test("Its own 4 risks and score 62, none from the deleted service agreement", () => {{
    pm.expect(d.risks).to.have.length(4);
    pm.expect(d.risks.map(r => r.title)).to.not.include("Renews automatically");
    pm.expect(d.contract.risk_score).to.eql(62);
}});
pm.test("Only the rental agreement's 12 clauses", () => pm.expect(d.clauses).to.have.length(12));
"""),
    req("Delete the only document → 409", "DELETE", "/documents/{{documentId}}", tests=error("ONLY_DOCUMENT", 409)),
])

SSE_PARSE = """
// The answer arrives as Server-Sent Events: blocks of "event: …" + "data: {json}", separated by a blank line.
const events = pm.response.text().trim().split("\\n\\n").map(block => {
    const lines = Object.fromEntries(block.split("\\n").map(l => [l.slice(0, l.indexOf(": ")), l.slice(l.indexOf(": ") + 2)]));
    return { event: lines.event, data: JSON.parse(lines.data) };
});
"""

assistant = folder("6. AI Assistant", "Ask questions about the uploaded rental agreement. Needs the vector index (ChromaDB server) and Ollama running.", [
    req("Start a chat about the uploaded contract", "POST", "/chat/sessions",
        body={"scope": "selected", "contract_ids": ["{{uploadedContractId}}"]}, tests=f"""
{status(201)}
const c = pm.response.json();
pm.test("A new, empty chat scoped to that contract", () => {{
    pm.expect(c.title).to.eql("New chat");
    pm.expect(c.scope).to.eql("selected");
    pm.expect(c.contract_ids).to.eql([pm.environment.get("uploadedContractId")]);
    pm.expect(c.messages).to.eql([]);
}});
pm.environment.set("chatId", c.id);
"""),
    req("A 'selected' chat without contracts → 422", "POST", "/chat/sessions", body={"scope": "selected", "contract_ids": []},
        tests=error("VALIDATION_ERROR", 422)),
    req("Ask: notice period", "POST", "/chat/sessions/{{chatId}}/messages", body={"content": "How much notice must I give to end the tenancy?"},
        desc="The whole answer at once. The first question after start-up can take ~20 s while the models load.", tests=f"""
{status(201)}
const r = pm.response.json(), a = r.assistant_message;
pm.test("A grounded answer with the notice period", () => {{
    pm.expect(a.grounded).to.eql(true);
    pm.expect(a.content).to.match(/two \\(2\\) months|2 months/);
}});
pm.test("It cites page 2 of the rental agreement", () => {{
    pm.expect(a.sources.length).to.be.above(0);
    pm.expect(a.sources.map(s => s.page_number)).to.include(2);
    pm.expect(a.content).to.include(`[${{a.sources[0].index}}]`);
}});
pm.environment.set("answerId", a.id);
pm.environment.set("questionId", r.user_message.id);
"""),
    req("Ask a follow-up: 'And the deposit?'", "POST", "/chat/sessions/{{chatId}}/messages", body={"content": "And the deposit?"}, tests=f"""
{status(201)}
const r = pm.response.json();
pm.test("Rewritten into a full question before searching", () => {{
    pm.expect(r.standalone_question).to.not.eql("And the deposit?");
    pm.expect(r.standalone_question.toLowerCase()).to.include("deposit");
}});
pm.test("Answered from the contract, with a citation", () => {{
    pm.expect(r.assistant_message.grounded).to.eql(true);
    pm.expect(r.assistant_message.sources.length).to.be.above(0);
}});
"""),
    req("Ask something the contract doesn't cover", "POST", "/chat/sessions/{{chatId}}/messages",
        body={"content": "Who won the cricket match yesterday?"}, tests=f"""
{status(201)}
const a = pm.response.json().assistant_message;
pm.test("Says it isn't in the documents instead of guessing", () => {{
    pm.expect(a.grounded).to.eql(false);
    pm.expect(a.sources).to.eql([]);
    pm.expect(a.content).to.include("couldn't find");
}});
"""),
    req("Ask with a streamed answer (Server-Sent Events)", "POST", "/chat/sessions/{{chatId}}/messages/stream",
        body={"content": "What do I have to pay for painting when I move out?"}, tests=f"""
{status(200)}
{SSE_PARSE}
pm.test("text/event-stream", () => pm.expect(pm.response.headers.get("Content-Type")).to.include("text/event-stream"));
pm.test("retrieved → tokens → done", () => {{
    pm.expect(events[0].event).to.eql("retrieved");
    pm.expect(events.filter(e => e.event === "token").length).to.be.above(1);
    pm.expect(events[events.length - 1].event).to.eql("done");
}});
pm.test("The tokens make up the saved answer, which cites the painting charge", () => {{
    const done = events[events.length - 1].data.assistant_message;
    pm.expect(done.content).to.include("15,000");
    pm.expect(done.sources.length).to.be.above(0);
}});
"""),
    req("Thumbs up on the first answer", "POST", "/chat/sessions/{{chatId}}/messages/{{answerId}}/feedback", body={"feedback": "up"},
        tests=f"""
{status(200)}
pm.test("Saved", () => pm.expect(pm.response.json().feedback).to.eql("up"));
"""),
    req("Feedback on a question → 409", "POST", "/chat/sessions/{{chatId}}/messages/{{questionId}}/feedback", body={"feedback": "down"},
        tests=error("NOT_AN_ANSWER", 409)),
    req("The chat with its history", "GET", "/chat/sessions/{{chatId}}", tests=f"""
{status(200)}
const c = pm.response.json();
pm.test("4 questions and 4 answers, titled after the first question", () => {{
    pm.expect(c.message_count).to.eql(8);
    pm.expect(c.title).to.eql("How much notice must I give to end the tenancy?");
    pm.expect(c.messages.map(m => m.role)).to.eql(["user", "assistant", "user", "assistant", "user", "assistant", "user", "assistant"]);
}});
pm.test("Each citation keeps its passage", () => pm.expect(c.messages[1].sources[0].snippet).to.be.a("string").and.not.empty);
"""),
    req("Rename the chat", "PATCH", "/chat/sessions/{{chatId}}", body={"title": "My lease questions"}, tests=f"""
{status(200)}
pm.test("Renamed", () => pm.expect(pm.response.json().title).to.eql("My lease questions"));
"""),
    req("List my chats", "GET", "/chat/sessions", tests=f"""
{status(200)}
pm.test("Our chat is listed", () => pm.expect(pm.response.json().map(c => c.id)).to.include(pm.environment.get("chatId")));
"""),
    req("Delete the chat", "DELETE", "/chat/sessions/{{chatId}}", tests=status(204)),
    req("Deleted chat → 404", "GET", "/chat/sessions/{{chatId}}", tests=error("CHAT_NOT_FOUND", 404)),
])

analysis = folder("7. Contract analysis", "What the worker's analysis found in the uploaded rental agreement (Phase 6): clauses, key terms, "
                  "risks, payments, reminders, plus compare, semantic search and reports. 'Explain again' needs Ollama.", [
    req("Analysis results on the contract", "GET", "/contracts/{{uploadedContractId}}", tests=f"""
{status(200)}
const d = pm.response.json();
pm.test("Dates, notice and renewal read from the text", () => {{
    pm.expect(d.contract.expiry_date).to.eql("2027-01-31");
    pm.expect(d.contract.notice_period_days).to.eql(60);
    pm.expect(d.contract.auto_renewal).to.eql(false);
}});
pm.test("12 clauses, 4 risks, risk score 62", () => {{
    pm.expect(d.clauses).to.have.length(12);
    pm.expect(d.risks).to.have.length(4);
    pm.expect(d.contract.risk_score).to.eql(62);
}});
pm.test("A summary and the monthly rent", () => {{
    pm.expect(d.executive_summary).to.be.a("string").and.not.empty;
    pm.expect(d.payments.map(p => p.frequency)).to.include("monthly");
}});
pm.test("Automatic reminders were created", () => pm.expect(d.reminders.filter(r => r.source === "auto").length).to.be.above(0));
pm.environment.set("entityId", d.entities[0].id);
pm.environment.set("riskId", d.risks[0].id);
"""),
    req("Clauses of the contract", "GET", "/contracts/{{uploadedContractId}}/clauses", tests=f"""
{status(200)}
const clauses = pm.response.json();
pm.test("12 clauses in page order, each with its original text", () => {{
    pm.expect(clauses).to.have.length(12);
    pm.expect(clauses[0].title).to.eql("Term");
    clauses.forEach(c => pm.expect(c.original_text).to.be.a("string").and.not.empty);
}});
pm.environment.set("clauseId", clauses.find(c => c.title === "Painting On Exit").id);
"""),
    req("Only the payment clauses", "GET", "/contracts/{{uploadedContractId}}/clauses?clause_type=payment", tests=f"""
{status(200)}
pm.test("Rent and Rent Increase", () => pm.expect(pm.response.json().map(c => c.title).sort()).to.eql(["Rent", "Rent Increase"]));
"""),
    req("Explain a clause again (AI)", "POST", "/clauses/{{clauseId}}/explain",
        desc="Asks the LLM for a new plain-English explanation. It is kept only if every number in it is in the clause.", tests=f"""
{status(200)}
const c = pm.response.json();
pm.test("A new AI explanation that keeps the Rs. 15,000", () => {{
    pm.expect(c.plain_english_source).to.eql("ai");
    pm.expect(c.plain_english).to.include("15,000");
}});
"""),
    req("Correct a clause (your own explanation)", "PATCH", "/clauses/{{clauseId}}",
        body={"plain_english": "I pay Rs. 15,000 for repainting when I move out."}, tests=f"""
{status(200)}
pm.test("Saved as written by the user", () => pm.expect(pm.response.json().plain_english_source).to.eql("user"));
"""),
    req("Clause that doesn't exist → 404", "GET", "/clauses/999999999", tests=error("CLAUSE_NOT_FOUND", 404)),
    req("Mark a key term as correct", "POST", "/entities/{{entityId}}/verify", tests=f"""
{status(200)}
pm.test("Verified", () => pm.expect(pm.response.json().user_verified).to.eql(true));
"""),
    req("Mark a risk reviewed", "PATCH", "/risks/{{riskId}}", body={"review_status": "reviewed"}, tests=f"""
{status(200)}
const r = pm.response.json();
pm.test("Reviewed, and the contract has one open risk fewer", () => {{
    pm.expect(r.risk.review_status).to.eql("reviewed");
    pm.expect(r.contract_open_risks).to.eql(3);
}});
"""),
    req("Compare two contracts", "POST", "/contracts/compare",
        body={"contract_a_id": "{{uploadedContractId}}", "contract_b_id": "{{contractId}}"}, tests=f"""
{status(200)}
const body = pm.response.json(), rows = Object.fromEntries(body.rows.map(r => [r.aspect, r]));
pm.test("Side by side: the rental agreement vs the service contract made in folder 3", () => {{
    pm.expect(rows["Type"].a).to.eql("Rental / Lease");
    pm.expect(rows["Notice period"].a).to.eql("60 days");
    pm.expect(body.differences).to.include("Type");
}});
"""),
    req("Compare a contract with itself → 422", "POST", "/contracts/compare",
        body={"contract_a_id": "{{uploadedContractId}}", "contract_b_id": "{{uploadedContractId}}"}, tests=error("SAME_CONTRACT", 422)),
    req("Semantic search across my contracts", "GET", "/contracts/search/semantic?q=refund of the security deposit", tests=f"""
{status(200)}
const top = pm.response.json().results[0];
pm.test("Finds the rental agreement, with the matching passage", () => {{
    pm.expect(top.contract_id).to.eql(pm.environment.get("uploadedContractId"));
    pm.expect(top.snippet.toLowerCase()).to.include("deposit");
}});
"""),
    req("Semantic search with nothing related", "GET", "/contracts/search/semantic?q=who won the cricket match", tests=f"""
{status(200)}
pm.test("No results rather than a weak guess", () => pm.expect(pm.response.json().results).to.eql([]));
"""),
    req("Make a contract report", "POST", "/reports", body={"kind": "contract", "contract_id": "{{uploadedContractId}}"}, tests=f"""
{status(201)}
const r = pm.response.json();
pm.test("A snapshot with every section", () => {{
    pm.expect(r.content).to.include.keys("contract", "executiveSummary", "keyTerms", "clauses", "risks", "payments", "dates");
    pm.expect(r.content.clauses).to.have.length(12);
    pm.expect(r.content.notLegalAdvice).to.eql(true);
}});
pm.environment.set("reportId", r.id);
"""),
    req("Make a portfolio report", "POST", "/reports", body={"kind": "portfolio"}, tests=f"""
{status(201)}
pm.test("Covers both contracts", () => pm.expect(pm.response.json().content.totals.contracts).to.eql(2));
pm.environment.set("portfolioReportId", pm.response.json().id);
"""),
    req("List my reports", "GET", "/reports", tests=f"""
{status(200)}
const rows = pm.response.json();
pm.test("Both reports, without their content", () => {{
    pm.expect(rows).to.have.length(2);
    pm.expect(rows[0]).to.not.have.property("content");
}});
"""),
    req("Read a report", "GET", "/reports/{{reportId}}", tests=f"""
{status(200)}
pm.test("Same snapshot", () => pm.expect(pm.response.json().content.contract.title).to.eql("Postman rental agreement"));
"""),
    req("Delete the portfolio report", "DELETE", "/reports/{{portfolioReportId}}", tests=status(204)),
    req("Deleted report → 404", "GET", "/reports/{{portfolioReportId}}", tests=error("REPORT_NOT_FOUND", 404)),
])

insights = folder("8. Risks & dashboard", "Overview endpoints, now filled by the analysis of the uploaded rental agreement.", [
    req("Portfolio risks", "GET", "/risks?page=1&page_size=20", tests=f"""
{status(200)}
pm.test("The rental agreement's 4 risks", () => {{
    const page = pm.response.json();
    pm.expect(page.total).to.eql(4);
    page.items.forEach(r => pm.expect(r.contract_id).to.eql(pm.environment.get("uploadedContractId")));
}});
"""),
    req("Risk summary", "GET", "/risks/summary", tests=f"""
{status(200)}
const s = pm.response.json();
pm.test("Has the chart groups", () => pm.expect(s).to.include.keys("open_by_severity", "open_by_category", "by_review_status", "riskiest_contracts"));
pm.test("3 open, 1 reviewed (folder 7)", () => {{
    pm.expect(Object.values(s.open_by_severity).reduce((a, b) => a + b, 0)).to.eql(3);
    pm.expect(s.by_review_status.reviewed).to.eql(1);
}});
pm.test("The rental agreement is the riskiest", () => pm.expect(s.riskiest_contracts[0].id).to.eql(pm.environment.get("uploadedContractId")));
"""),
    req("Dashboard", "GET", "/dashboard", tests=f"""
{status(200)}
const d = pm.response.json();
pm.test("Counts our two contracts", () => pm.expect(d.stats.total_contracts).to.eql(2));
pm.test("Expiry timeline covers 12 months", () => pm.expect(d.expiry_timeline).to.have.length(12));
"""),
])

account = folder("9. My account", "Profile, preferences, signed-in devices and data export.", [
    req("Update profile", "PATCH", "/users/me", body={"organization": "Postman QA"}, tests=f"""
{status(200)}
pm.test("Organisation changed", () => pm.expect(pm.response.json().organization).to.eql("Postman QA"));
"""),
    req("Get settings", "GET", "/users/me/settings", tests=f"""
{status(200)}
pm.test("Two groups of settings", () => pm.expect(pm.response.json()).to.have.keys("notifications", "ai"));
"""),
    req("Turn off in-app alerts", "PATCH", "/users/me/settings", body={"notifications": {"in_app_alerts": False}}, tests=f"""
{status(200)}
pm.test("Saved", () => pm.expect(pm.response.json().notifications.in_app_alerts).to.eql(false));
"""),
    req("Sign in on a second device", "POST", "/auth/login", public=True,
        body={"email": "{{testEmail}}", "password": "{{testPassword}}"}, tests=f"""
{status(200)}
pm.environment.set("secondRefreshToken", pm.response.json().refresh_token);
"""),
    req("Signed-in devices", "GET", "/users/me/sessions", tests=f"""
{status(200)}
const sessions = pm.response.json();
pm.test("Two devices, exactly one is this one", () => {{
    pm.expect(sessions).to.have.length(2);
    pm.expect(sessions.filter(s => s.current)).to.have.length(1);
}});
"""),
    req("Sign out the second device", "POST", "/auth/logout", public=True, body={"refresh_token": "{{secondRefreshToken}}"},
        tests=status(204)),
    req("Now one device", "GET", "/users/me/sessions", tests=f"""
{status(200)}
pm.test("Only this device is left", () => pm.expect(pm.response.json()).to.have.length(1));
"""),
    req("Change password", "POST", "/users/me/change-password",
        pre="""pm.environment.set("newPassword", "Pn" + Math.random().toString(36).slice(2, 10) + "8");""",
        body={"current_password": "{{testPassword}}", "new_password": "{{newPassword}}"}, tests=f"""
{status(200)}
pm.test("No other devices to sign out", () => pm.expect(pm.response.json().revoked).to.eql(0));
pm.environment.set("testPassword", pm.environment.get("newPassword"));
pm.environment.unset("newPassword");
"""),
    req("Export my data", "GET", "/users/me/export", tests=f"""
{status(200)}
pm.test("Downloads as a file", () => pm.expect(pm.response.headers.get("Content-Disposition")).to.include("attachment"));
const exported = pm.response.json();
pm.test("Contains my contracts, never the password hash", () => {{
    pm.expect(exported.contracts).to.have.length(2);
    pm.expect(exported.user).to.not.have.property("password_hash");
}});
"""),
])

cleanup = folder("10. Security checks & clean-up", "Refresh-token reuse detection, then delete the throw-away account.", [
    req("Refresh (remember the old token)", "POST", "/auth/refresh", public=True, body={"refresh_token": "{{refreshToken}}"},
        tests=f"""
{status(200)}
pm.environment.set("oldRefreshToken", pm.environment.get("refreshToken"));
pm.environment.set("refreshToken", pm.response.json().refresh_token);
pm.environment.set("accessToken", pm.response.json().access_token);
"""),
    req("Reuse the old refresh token → 401", "POST", "/auth/refresh", public=True, body={"refresh_token": "{{oldRefreshToken}}"},
        desc="A used refresh token showing up again means it was probably stolen: the API ends ALL sessions.",
        tests=error("INVALID_REFRESH_TOKEN", 401)),
    req("Even the newest refresh token is now dead → 401", "POST", "/auth/refresh", public=True,
        body={"refresh_token": "{{refreshToken}}"}, tests=error("INVALID_REFRESH_TOKEN", 401)),
    req("Delete account with wrong password → 400", "DELETE", "/users/me",
        body={"confirm_email": "{{testEmail}}", "password": "wrong-password-1"}, tests=error("WRONG_PASSWORD", 400)),
    req("Delete account", "DELETE", "/users/me", body={"confirm_email": "{{testEmail}}", "password": "{{testPassword}}"},
        desc="Removes the account and everything in it (contracts, uploads on disk, reminders, sessions).",
        tests=status(204)),
    req("Login after deletion → 401", "POST", "/auth/login", public=True,
        body={"email": "{{testEmail}}", "password": "{{testPassword}}"}, tests=f"""
{error("INVALID_CREDENTIALS", 401)}
// Tidy the environment: nothing from this run is useful any more.
["accessToken", "refreshToken", "oldRefreshToken", "secondRefreshToken", "testEmail", "testPassword", "userId",
 "contractId", "reminderId", "reminderDue", "documentId", "documentV2Id", "uploadedContractId", "blankDocumentId", "chatId",
 "answerId", "questionId", "clauseId", "entityId", "riskId", "reportId", "portfolioReportId", "pollStarted"].forEach(k => pm.environment.unset(k));
"""),
])

collection = {
    "info": {
        "name": "ClauseWise API",
        "description": (
            "Every ClauseWise endpoint, in the order a real user would use them. Run the whole collection top to bottom: "
            "it registers a throw-away account, signs in (the token is saved automatically), exercises contracts, "
            "reminders, uploads, the AI assistant, contract analysis, risks, dashboard and account endpoints, then deletes the account again — so it never "
            "changes the demo data.\n\nCommand line: `npx newman run postman/ClauseWise.postman_collection.json "
            "-e postman/ClauseWise.local.postman_environment.json --working-dir postman` — with the API AND the worker running."
        ),
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{accessToken}}", "type": "string"}]},
    "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": js(COLLECTION_TESTS)}}],
    "item": [health, auth, contracts, reminders, documents, assistant, analysis, insights, account, cleanup],
}

environment = {
    "name": "ClauseWise — local",
    "values": [
        {"key": "baseUrl", "value": "http://localhost:8000/api/v1", "type": "default", "enabled": True},
        {"key": "accessToken", "value": "", "type": "secret", "enabled": True},
        {"key": "refreshToken", "value": "", "type": "secret", "enabled": True},
    ],
    "_postman_variable_scope": "environment",
}

OUT.mkdir(exist_ok=True)
(OUT / "ClauseWise.postman_collection.json").write_text(json.dumps(collection, indent=2, ensure_ascii=False) + "\n")
(OUT / "ClauseWise.local.postman_environment.json").write_text(json.dumps(environment, indent=2, ensure_ascii=False) + "\n")
print("requests:", sum(len(f["item"]) for f in collection["item"]))
