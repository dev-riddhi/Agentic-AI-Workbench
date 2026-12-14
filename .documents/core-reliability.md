# Phase 1 • Core reliability and security

[Access and upgrades](access-and-scheduling.md) · [Backend](backend.md) · [Console](frontend.md) · [Next phases](remaining-work.md)

## Upgrade

Stop the API, let active downloads finish, and back up the database and storage directories together. Update the API and console together. This phase has no database migration. Sign in again after upgrading. Existing API clients can continue to use the JSON token endpoints.

The target is one trusted workstation running one API process. Start with synthetic data. Validation checks model structure. It cannot establish provenance, model quality, or compatibility with a particular llama.cpp build.

## Choose the network mode

**Connected** is the default for existing installations. For **Local only**, set the environment variable in the API process before launch. From `backend` in PowerShell, after installing dependencies and building the frontend, run

```powershell
$env:WORKBENCH_NETWORK_MODE = "local-only"
uv run --no-sync uvicorn main:app --host 127.0.0.1 --port 8000
```

Restart the API to change modes. An unrecognized mode stops startup. Open the header status panel to see the effective policy, or check `GET /api/v1/runtime/status` for `network_mode` and `provider`.

![Local-only runtime status in the mobile Model Hub](output/playwright/local-only.png)

| Capability | Local only | Connected |
| --- | --- | --- |
| Local GGUF, notes, uploads, document search, saved work | Available | Available |
| Inference | Loopback llama.cpp only. Proxy discovery and HTTP redirects disabled on local inference clients. | Local by default. Administrators can enable hosted Gemini testing. |
| Hosted accounts and web tools | Requests and new consent blocked. Local grant removal remains available. | Subject to each account, grant and agent tool assignment. |
| Model installation | Local GGUF upload | Upload or Hugging Face download |

The [policy](../backend/app/network.py) applies in API handlers and worker paths. Agents configured with hosted grants or web tools fail before inference in local-only mode. Remove the dependency to run locally. The saved Gemini preference is masked while local-only mode is active. Check it before resuming connected work. Disconnecting an account offline cannot revoke the remote grant. Revoke it with the provider separately.

This is an application policy. Package installation, building the console, operator-opened external links, mounted storage, other processes and custom code are outside its scope. Verify a prepared installation under host-level outbound restrictions before using it offline with private data.

## Install and start a model

1. Choose **Model Hub → Upload Local GGUF**, or use a repository and filename in connected mode. Use a single complete file. Sharded models need a separate import workflow.
2. [Storage](../backend/app/features/ai_model/storage.py) stages files under `AI_MODELS_DIR`, which defaults to `backend/models`. A [short-lived reader](../backend/app/features/ai_model/gguf_worker.py) checks the GGUF header, architecture, tensor shapes, offsets, alignment and file bounds. It has 45 seconds. Up to two imports and two validations may run at once.
3. Each successful import gets a separate directory. An existing local upload with the same filename returns 409. Choose a new name. Downloads reuse the repository and filename pair. Interrupted transfers become failed records on startup. Retry from Model Hub.
4. **Runtime** lists ready models by ID and shows their source. The server checks the recorded size and validates structure again before stopping the current process. Keep models under the configured root. Move or reimport unmanaged files first. A valid model can still fail to start for other reasons, including unsupported architecture or insufficient memory.
5. File publication and database commit are separate. A crash can leave temporary or unregistered files. Stop the API and compare the catalog with a trusted backup before cleaning up. Keep the prior installation until the replacement is ready.

## Browser sessions

The [console](../frontend/lib/api/client.ts) uses `/api/v1/users/session/login`, `resume`, `refresh` and `logout`. Refresh credentials use a path-scoped HttpOnly session cookie, strict same-site handling and the Secure flag on HTTPS. Browser requests require an allowed origin and a console header. Resume, refresh and logout also bind a marker to the cookie. Tabs coordinate rotation through Web Locks where available. The [account flow](account-access.md) keeps bearer access tokens in tab memory. Local storage contains an account ID and session markers that cannot authenticate on their own. Use a dedicated trusted browser profile.

The API accepts loopback console origins on ports 3000 and 8000. For an additional console port set `WORKBENCH_UI_ORIGIN` to its exact origin before launch. Keep the console and API on the same site. Rotations retain the original seven-day expiry. Access tokens expire after 30 minutes or when the session is revoked. Session responses request no caching. Account and client attempt limits apply across browser and JSON endpoints. On HTTP 429 wait for `Retry-After`. Limits are in memory and reset on API restart.

For design background see the OWASP [authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) and [session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) guides.

## Cancellation and verification

The [agent runtime](../backend/app/runtime/agent_runtime.py) checks elapsed time with a monotonic clock. It stops waiting for model discovery, agent inference and ordinary read-only tools on cancellation or deadline. [Read workers](../backend/app/runtime/bounded.py) check the wait every 100 ms. Up to eight unfinished reads may exist per process. A late reply is discarded and its worker keeps its slot until it exits. Stopping the wait does not cancel remote computation. File mutations, arbitrary API requests and connector operations still finish cooperatively. Check history before retrying.

From `backend` run

```powershell
uv run --locked python -m unittest test.test_model_imports test.test_core_policy test.test_agent_stream test.test_gmail
```

[Model tests](../backend/test/test_model_imports.py) use a small real GGUF container, simulated downloads and disposable storage. [Policy tests](../backend/test/test_core_policy.py) exercise session rotation, throttling, provider gates, cancellation and worker capacity. The [Chrome fixture](../backend/test/browser_connections.py) expires a browser access token, verifies rotation and checks the local-only controls. See [CI](ci.md) for the complete regression suite.
