# Search a PDF and check the source

[Document search and permissions](document-search.md) · [Access checks](connector-health.md) · [Remaining work](remaining-work.md)

Open **Documents → Search contents**. Select up to eight stored files in the order you want them numbered. You can mix PDFs, DOCX, Markdown and plain text. Enter a literal word or phrase. Search works locally without starting a model.

![The synthetic Atlas brief has a match on page 2 and no searchable text on page 3](output/playwright/pdf-search.png)

## Read the result

In the example, searching for `launch` finds “Design signs off before the launch window.” The reference `[D3:P2:L1]` means the third file selected, the second physical page counting from the beginning of the PDF, and the first line extracted on that page. Plain text keeps the format `[D1:L2]`. Open a reference under **Document search results** on a saved run to check the excerpt.

Physical page numbers include covers, blank pages and inserts. Printed page labels can differ. Line numbers follow the parser's reading order. Columns, tables, ligatures, invisible text and line breaks can all affect the result. Compare important claims with the original PDF. A valid citation only confirms that the tool returned that location.

| What you see | What to do |
| --- | --- |
| A page has no searchable text | Other pages remain searchable. Inspect the listed page yourself. It may be blank or image-only. Some pages with a text header can still contain unreadable images. |
| No searchable text in the PDF | Try [local OCR](document-retrieval.md) if configured, remove the file or upload a searchable copy. The whole search stops to avoid silently excluding a selected file. |
| Encrypted, unreadable or over the limit | Select a supported copy or split the document and upload the relevant section. Search uses a strict parser. |
| Search busy or extraction unavailable | Retry after other searches finish. Try a smaller file and check whether the host allows child processes and resource limits. |
| No matching lines | Try a shorter literal term that fits on one extracted line. Check any page warnings before concluding the information is absent. |

## Access and limits

- Each PDF can contain up to 4 MiB, 50 pages and 131,072 extracted characters. Optional OCR handles up to four pages without text per PDF. Indexes stay in memory. This applies to uploaded document search. Drive, local notes and ordinary file tools retain their own rules.
- [Grant access](document-search.md#grant-access-to-a-local-agent) only after reviewing the full selection. The agent can search every extracted line of each approved version, even on scheduled runs. Search results flag pages without text and completed agent answers include a warning when coverage was partial.
- [The upload reader](../backend/app/connectors/uploads.py) checks ownership and file identity. PDF revisions include the file bytes, extraction format and installed `pypdf` version. A parser upgrade can invalidate a saved reference even when the file is unchanged. Review the new results and replace the grant. Previous answers remain in history.
- [The launcher](../backend/app/connectors/pdf_text.py) sends bytes to a [short-lived worker](../backend/app/connectors/pdf_worker.py). At most two workers run per backend process. Each has an eight-second timeout (12 seconds with OCR) within a 15-second extraction budget per selection. A 256 MiB ceiling applies to process memory on Windows and virtual address space on POSIX. Extraction stops if the limit cannot be installed. These are resource controls. The process still runs as the backend OS user. Use trusted test files.
- The API returns `skipped_pages` keyed by document slot, for example `{"D3":[3]}`. Supply the one-based `page` from the saved PDF source on excerpt requests. Omit it for Markdown and plain text. Include `ocr_revision` when present. OCR grant checks re-extract recognized text for comparison. No schema migration is needed.

## Verify

From `backend` run `uv run python -m unittest test.test_pdf_search test.test_document_search`. The [PDF tests](../backend/test/test_pdf_search.py) generate synthetic documents and exercise actual extraction, permissions, page numbering, oversized and unreadable input, version changes during extraction, timeouts and saved citations. The [browser regression](connector-health.md#repeatable-verification) checks a mixed search, an image-only document, access changes and a saved PDF reference at phone width. Real-model answer quality requires separate checks.
