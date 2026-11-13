# ClauseWise — Postman collection

| File | What it is |
|---|---|
| `ClauseWise.postman_collection.json` | 56 requests in 8 folders, each with test scripts |
| `ClauseWise.local.postman_environment.json` | `baseUrl` (http://localhost:8000/api/v1) plus empty token slots |
| `fixtures/` | Files the upload requests send: two small valid PDFs and a text file named `.pdf` |

The run is **self-contained**:
1. It registers a throw-away account (`postman.<timestamp>@example.com`, random test password).
2. It signs in. The **Login** request's test script saves `accessToken` / `refreshToken` into the environment, and the collection's Bearer auth sends `{{accessToken}}` on every request.
3. It exercises every endpoint group.
4. It **deletes the account**, so your demo data is never changed and no uploaded files are left behind.

## Run it from the command line (Newman)

Start the API first (`cd backend && .venv/bin/uvicorn app.main:app --port 8000`). Then, from the repository root:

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
