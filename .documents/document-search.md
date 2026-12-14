# Search uploaded documents

Open **Documents → Search contents** to find text in selected Markdown, plain-text, DOCX and [PDF files](pdf-search.md). Literal and ranked search work without a model or an agent. See [document retrieval](document-retrieval.md) for Word coverage, optional semantic search and OCR. A separate permission lets one local agent search specific file versions on manual and scheduled runs.

![Searching two synthetic uploads for launch and reviewing a scheduled agent](output/playwright/document-search.png)

## Try a search

1. Upload a UTF-8 `.md` or `.txt` file in **Documents**. Use test data. The picker supports eight files in total. Each text or Markdown file can be up to 128 KiB. Text PDFs have [separate limits](pdf-search.md#access-and-limits). The filter on the main Documents page searches filenames.
2. Open **Search contents**. Choose files in the order you want them numbered. The short ID distinguishes files with identical names. Filtering the list keeps earlier selections.
3. In **Literal** mode, search for a literal word or phrase up to 120 characters long. Matching ignores case and stays within one line. For example, `launch` finds both “Launch planning” and “Confirm launch readiness”. Regular expression characters are treated literally.
4. Read the highlighted excerpts. `[D1:L3]` identifies line 3 of the first selected document, including blank lines in the count. Each page shows up to eight matching lines in selection order. A long line shows up to 400 characters around the first occurrence. Ellipses mark omitted text.

An empty result means no line met the current search criteria. Check PDF page warnings for gaps in coverage. Try a shorter phrase or another spelling. If a source cannot be verified, the search stops with an error. Check file availability, size and encoding, then select again.

## Grant access to a local agent

1. Use local inference, a running model and a dedicated agent with no ordinary tools or other connections. In **Search contents**, run a search to verify the selected file versions. Choose the agent, review its next run, then choose **Save access** and **Confirm access**.
2. Review all files in the confirmation. Permission covers **every line of every selected file**, including files hidden by a filter or without matches. The agent chooses its own queries. Uploading a file or attaching it in the agent builder does not grant search access.
3. Use **Check access** to verify the saved versions. Run manually before scheduling. For example, try this request.

   > Search the selected documents for “launch”. When does the window open? Quote the relevant time and include the exact line reference from the search result. If there is no supporting line, say so.

4. Open the saved run. Under **Document search results**, expand the reference to read the original excerpt. The list covers all lines returned by the tool. A valid reference establishes that the line was retrieved. Check whether the answer accurately represents it.
5. Use **Edit** to change the selection, search again, then **Replace access**. Use **Revoke** to remove the permission. Editing or revoking blocks later requests from an old run. Pause schedules separately. Revocation cannot erase excerpts already delivered to the model or copies in saved answers and outputs.

## Versions, boundaries and limits

- Each saved reference pairs the upload ID with a SHA-256 digest of the file bytes. PDF digests also include the parser version and extraction format. DOCX uses a versioned body format. OCR adds a digest of recognized content. Changed content or a missing file invalidates the selection. Uploading another copy with the same name creates a new ID. Reselect files and save again. Restoring identical bytes under the same ID with the same parser restores the same revision.
- The [reader](../backend/app/connectors/uploads.py) checks ownership, the user's upload directory, storage naming and extension, then reuses the [bounded local file reader](../backend/app/connectors/local_notes.py). The reader rejects redirected paths, links and oversize files. Text and Markdown must be valid UTF-8 without NUL bytes. Older files outside the current storage layout may require a fresh upload.
- Each query scans the selected files locally. Ranked and semantic modes reuse bounded indexes in memory. PDF and DOCX extraction runs on demand. The agent sees filenames, excerpts, clipping flags and citation labels. The [policy](../backend/app/features/connections/policy.py) checks the grant and file versions before and after the agent search. Enabling Gemini testing or ordinary tools pauses this search permission. Ordinary file tools have their own broader workspace access.
- For a completed run using document search, the [runtime](../backend/app/runtime/agent_runtime.py) returns an insufficient-evidence message if no search produced hits, the model skipped search, or the answer omitted valid citations or used an unknown `[D…:L…]` or `[D…:P…:L…]` reference. Readers still need to verify factual accuracy. The audit records file identity, name, version and excerpt coordinates. Search arguments and excerpt text are omitted. User prompts and answers can still contain sensitive content.
- The owner can reopen saved references after revocation while the matching upload still exists. Preview requests never substitute a different revision. Deleting a document does not delete previously saved answers.

## Implementation and verification

The [authenticated API](../backend/app/features/documents/search_routes.py) reuses existing connection and grant tables. This feature requires no migration, provider credentials or external service.

| Endpoint under `/api/v1/documents` | Purpose |
| --- | --- |
| `GET /search/options` | Check host support for local embeddings and OCR. |
| `POST /search` | Supply ordered `document_ids`, `query`, optional `mode` and `ocr`. For later pages pass the returned `resources` and `next_offset` as `offset`. |
| `PUT /grants/{agent_id}` | Supply the reviewed `resources`. Include the current grant `version` from the connections catalog for edits. |
| `DELETE /grants/{agent_id}` | Remove this agent's document search grant. |
| `GET /{document_id}/excerpt` | Supply `revision`, `line` and `start` from a saved source. Include `page` for a PDF and `ocr_revision` when present. The server checks ownership and current bytes. |

Run `uv run python -m unittest test.test_pdf_search test.test_document_search` from `backend`. The [offline tests](../backend/test/test_document_search.py) cover real uploads in temporary directories, duplicate names, pagination, invalid selections, cross-account isolation, access changes during search, unsupported citations and scheduled runs with a scripted model. The [browser regression](connector-health.md#repeatable-verification) checks the UI and a saved reference before and after deletion. Validate retrieval and citation quality with your chosen local GGUF before relying on scheduled results.
