# Phase 3 · Document retrieval

14 December 2026 · [Search and grant access](document-search.md) · [PDF references](pdf-search.md) · [Remaining phases](remaining-work.md)

Open **Documents → Search contents**. Choose up to eight files in citation order. The filename filter changes which files appear in the picker. The search field on the right looks inside the files you selected.

![A ranked search for approval and budget returns the relevant Word table row first](output/playwright/retrieval.png)

## Choose a search mode

| Mode | Use it for | How it works |
| --- | --- | --- |
| Literal | Names, exact phrases and identifiers | Default. Searches each line for the complete case-insensitive query, including punctuation. Results follow selection and line order. |
| Ranked | Words in different positions, such as `approval budget` | BM25 ranks passages by matching words and their rarity within the selected files. Common English function words are ignored. A result can match only part of the query. |
| Semantic | A paraphrase such as `car parking` for “Automobiles are parked in the north lot” | Adds a local English embedding model to the word ranking. **Related meaning** identifies suggestions without a matching keyword. Review the line before relying on it. |

Every result links to a document slot and an extracted line. Saved runs reopen the excerpt against that file version. A citation establishes the location retrieved. It cannot establish that the answer is correct. Use literal search when a ranked query has only common words or when punctuation matters.

## File coverage and OCR

- **DOCX** supports standard Word body paragraphs, headings, hyperlink text and top-level table rows. An extracted line represents one nonempty paragraph or one row with cells separated by ` | `. Whitespace is normalized. Line numbers follow body order. Word pagination, headers, footers, notes, nested tables, drawings and tracked revisions are outside this extraction. Accept pending edits and review the saved copy first. The worker reads only `word/document.xml`, with limits of 512 archive entries, 4 MiB each for the archive and body XML and 131,072 extracted characters. It never opens linked targets.
- **PDF** retains physical page numbers. Select **Use local OCR on pages without text** to recognize English on up to four such pages per PDF. The worker rasterizes these pages locally, limiting the longest side to 2,100 pixels. It preserves existing extracted text, including imperfect text layers. An image alongside machine-readable text on one page is outside this OCR pass. Empty pages stay in the page count. Warnings identify gaps and OCR results are labeled.
- **Markdown and plain text** keep their UTF-8, 128 KiB limit and original line numbers. All formats return up to eight lines per page and 400 characters per excerpt.

Saving a grant includes all searchable lines in the selected revisions. The agent can choose any available ranking mode. Only the owner can enable OCR. A saved OCR selection includes a digest of the recognized page content and page assignments in addition to the file revision. A change in recognition output blocks reuse until the owner reviews and replaces the grant. Access checks and saved excerpts may run OCR again. Check figures and names against the original page.

## Setup on one workstation

Run `uv sync --locked` from `backend`. There is no schema migration. DOCX and ranked search work immediately. Existing plain-text and PDF grants retain their prior meaning. Configure either optional feature independently in the API process environment. Restart the API and reopen **Search contents** after changing that environment.

**Semantic search.** On a connected host choose a dedicated directory outside the repository, uploads and agent output folders. In PowerShell from `backend` run

```powershell
$env:WORKBENCH_EMBEDDINGS = Join-Path $env:LOCALAPPDATA "Workbench\potion-base-8M"
uv run --no-sync python -m app.prepare_embeddings
```

The [setup command](../backend/app/prepare_embeddings.py) downloads only the tokenizer and embedding table, about 31 MB combined, from a pinned revision of [Potion base 8M](https://huggingface.co/minishlab/potion-base-8M/tree/bf8b056651a2c21b8d2565580b8569da283cab23). The [loader](../backend/app/connectors/embeddings.py) verifies both SHA-256 hashes before first use. Existing mismatched files cause an error. Use a new empty folder if verification fails. The installer honors `WORKBENCH_NETWORK_MODE=local-only`. For an offline host, transfer the two verified files during provisioning and point `WORKBENCH_EMBEDDINGS` at their absolute directory. No search downloads a model or sends queries or documents to a provider.

**Local OCR.** Install Tesseract and English language data on the host. Set `WORKBENCH_TESSERACT` to the absolute executable path. For a PowerShell session where the executable is already on PATH, use `$env:WORKBENCH_TESSERACT = (Get-Command tesseract.exe).Source`. On Linux an example is `export WORKBENCH_TESSERACT=/usr/bin/tesseract`. Set `TESSDATA_PREFIX` if the installation needs a custom language-data directory. Use a trusted executable and trusted test documents. The process runs with the API user's permissions. A worker gets up to 12 seconds for OCR, including up to four seconds per page, within the 15-second selection budget. Split large scans if processing exceeds the budget.

## API and index lifecycle

[Search routes](../backend/app/features/documents/search_routes.py) use account authentication. `GET /api/v1/documents/search/options` reports whether the optional files and executable are present. The first actual use verifies weights and exercises OCR. `POST /api/v1/documents/search` accepts `mode` (literal, ranked or semantic) and `ocr` (default false). Keep the same query, mode, ordered IDs and returned resources when paging. The tool schema omits OCR and file selection. The server reads them from the saved grant. Excerpts from OCR selections require the returned `ocr_revision` along with the ordinary PDF source fields.

The [in-memory index](../backend/app/connectors/document_index.py) is built on demand, keyed by owner, upload, revision and ranking method. At most 12 indexes are retained per API process. They hold terms, offsets and optional vectors. Restarting clears them. Deleting a document evicts its entries. Every read still verifies ownership and current bytes, parses the selected inputs and checks for changed files before returning results. Agent calls also recheck the grant. Ordinary source auditing saves locations and flags. It excludes the search terms and extracted passages. Saved model answers can include quoted content.

Two ranking requests can run concurrently. Each file allows 2,048 overlapping 400-character passages and 32,768 indexed words. A larger file can still use literal search within the format limits. Ranking returns the best passage per line, with a maximum of 80 lines. Ties follow selection, page and line order. Semantic ranking combines normalized BM25 (40%) and positive cosine similarity (60%). A passage without a keyword match needs cosine similarity of at least 0.45. These weights and the cutoff are initial choices for English test data.

## Reproduce the evaluation

From `backend` run `uv run --no-sync python -m unittest -v test.test_retrieval test.test_document_search test.test_pdf_search` and `uv run --no-sync python -m test.benchmark_retrieval`. The [integration cases](../backend/test/test_retrieval.py) cover DOCX, mixed scans, citation reopening, missing optional tools, access changes, deletion and changed recognition. The real model and Tesseract tests run when configured. Linux CI provisions Tesseract. The [browser test](../backend/test/connections.js) checks Word results, highlights, phone layout and mode changes.

The [synthetic sample](../backend/test/benchmark_retrieval.py) compares the first returned line to a labeled location. Negative queries should return no lines.

| Mode | Exact phrases | Reordered or separated words | Paraphrases | Correct empty results |
| --- | ---: | ---: | ---: | ---: |
| Literal | 4/4 | 0/4 | 0/4 | 2/2 |
| Ranked | 4/4 | 4/4 | 0/4 | 2/2 |
| Semantic | 4/4 | 4/4 | 4/4 | 2/2 |

On a separate 1,500-line Windows sample, first ranked retrieval took 20.22 ms and the next nine reads had a median of 0.85 ms. Semantic retrieval took 109.27 ms and 1.86 ms respectively. Literal search took 0.14 ms and 0.10 ms. These samples exclude HTTP, extraction, disk reads and model startup. This small fixture tests behavior. Evaluate larger collections, noisy scans, multilingual material and actual agent answers before making quality or deployment claims.
