# ClauseWise — Postman collection

| File | What it is |
|---|---|
| `ClauseWise.postman_collection.json` | 97 requests in 10 folders, each with test scripts |
| `ClauseWise.local.postman_environment.json` | `baseUrl` (http://localhost:8000/api/v1) plus empty token slots |
| `fixtures/` | Files the upload requests send: a typed rental agreement, a typed + scanned agreement (v2), a PDF with only blank pages, and a text file named `.pdf` |
| `build_collection.py` | Generates both JSON files. **Edit this, not the JSON**, then run `python3 postman/build_collection.py` |

The run is **self-contained**:
1. It registers a throw-away account (`postman.<timestamp>@example.com`, random test password).
2. It signs in. The **Login** request's test script saves `accessToken` / `refreshToken` into the environment, and the collection's Bearer auth sends `{{accessToken}}` on every request.
3. It exercises every endpoint group. Uploads are **followed through processing**: the "Wait until…" requests poll `/status` every second (up to 4 minutes, because the worker also analyses each upload with the LLM: ~30–60 s per document with llama3) until the worker has finished, then check the page text and chunks. A blank PDF is used to test failure → Try again → delete. Deleting the newer version makes the worker analyse the rental agreement again, and the run checks the contract shows its own risks again.
4. **7. Contract analysis** checks what the analysis found (12 clauses, 4 risks, score 62, summary, payments, automatic reminders), then clauses (filter, explain again with the LLM, your own correction), key-term verification, risk review, compare, semantic search and reports.
5. It **deletes the account**, so your demo data is never changed and no uploaded files are left behind.

## Run it from the command line (Newman)

Start the vector index, the API **and the worker** first, each in its own terminal:

```bash
cd backend && .venv/bin/chroma run --path storage/chroma --port 8001
cd backend && .venv/bin/uvicorn app.main:app --port 8000
cd backend && .venv/bin/python -m app.workers.processor
```

Without the worker, the "Wait until…" requests fail after 4 minutes with "is the worker running?". The **6. AI Assistant** and **7. Contract analysis** folders also need Ollama with the model pulled (`ollama pull llama3`); questions and "explain again" may take several seconds (up to ~20 s while the model first loads), so they get a 60 s limit instead of the usual 2 s. A whole run takes about 3 minutes.

**After changing backend code, restart the API and the worker** (they don't reload by themselves). In 6.8 a run against an API started before the change failed in a way that looked like a bug in the new code. Then, from the repository root:

```bash
npx newman@6.2.1 run postman/ClauseWise.postman_collection.json -e postman/ClauseWise.local.postman_environment.json --working-dir postman
```

`--working-dir postman` tells Newman where the upload requests' `fixtures/…` files are.

## Run it in the Postman app

1. **Import** both JSON files and pick the **ClauseWise — local** environment (top right).
2. **Settings → General → Working directory**: choose this `postman` folder, so the uploads find `fixtures/`.
3. Open the collection, click **Run**, then **Run ClauseWise API**. Run the folders in order, because later requests use ids saved by earlier ones.

To try one request by hand, run **2. Auth → Register** and **Login** first: after that, every request is signed in.

## Where the tests live

- **Collection → Scripts → Post-response:** checks that apply to every request: `X-Request-ID` present, response under 2 s, standard error shape on 4xx/5xx.
- **Each request → Scripts → Post-response:** the request's own status code and body checks, plus `pm.environment.set(...)` for the ids later requests need.
