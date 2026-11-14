# ClauseWise — Postman collection

| File | What it is |
|---|---|
| `ClauseWise.postman_collection.json` | 77 requests in 9 folders, each with test scripts |
| `ClauseWise.local.postman_environment.json` | `baseUrl` (http://localhost:8000/api/v1) plus empty token slots |
| `fixtures/` | Files the upload requests send: a typed rental agreement, a typed + scanned agreement (v2), a PDF with only blank pages, and a text file named `.pdf` |
| `build_collection.py` | Generates both JSON files. **Edit this, not the JSON**, then run `python3 postman/build_collection.py` |

The run is **self-contained**:
1. It registers a throw-away account (`postman.<timestamp>@example.com`, random test password).
2. It signs in. The **Login** request's test script saves `accessToken` / `refreshToken` into the environment, and the collection's Bearer auth sends `{{accessToken}}` on every request.
3. It exercises every endpoint group. Uploads are **followed through processing**: the "Wait until…" requests poll `/status` every 0.5 s (up to 20 s) until the worker has finished, then check the page text and chunks. A blank PDF is used to test failure → Try again → delete.
4. It **deletes the account**, so your demo data is never changed and no uploaded files are left behind.

## Run it from the command line (Newman)

Start the vector index, the API **and the worker** first, each in its own terminal:

```bash
cd backend && .venv/bin/chroma run --path storage/chroma --port 8001
cd backend && .venv/bin/uvicorn app.main:app --port 8000
cd backend && .venv/bin/python -m app.workers.processor
```

Without the worker, the "Wait until…" requests fail after 20 s with "is the worker running?". The **6. AI Assistant** folder also needs Ollama with the model pulled (`ollama pull llama3`); its questions may take several seconds (up to ~20 s while the model first loads), so they get a 60 s limit instead of the usual 2 s. Then, from the repository root:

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
