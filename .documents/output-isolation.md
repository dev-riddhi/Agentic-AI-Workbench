# Generated files by run

[Run history](run-history.md) · [Access and upgrades](access-and-scheduling.md) · [Remaining work](remaining-work.md)

Two agents can now write `reports/memo.md` at the same time. Each run keeps its own copy. In **Outputs**, use the run ID next to the filename to open the saved action. The table, cards and delete prompt use the same short ID. Links and file operations use full IDs. An older result with no saved action has no run link.

![Mobile output card with a filename and a link to the originating run](output/playwright/output-isolation.png)

## Where the file goes

1. The [runtime](../backend/app/runtime/agent_runtime.py) provides the account and execution IDs for manual and scheduled work. [File tools](../backend/app/tools/file/file_security.py) resolve output paths under `backend/outputs/<owner UUID>/runs/<execution UUID>/`. Automatic final answers and document writers use the same directory. Standalone utilities outside an execution retain their local working directory under `backend/outputs/`.
2. Use `outputs/memo.md` for the current result and `uploads/memo.md` for an existing input. A bare filename selects a current result first, then an upload. Ordinary read tools can still read account uploads. Use [document search](document-search.md) for explicit per-agent document selection.
3. A writer can replace a name within its own run. Use `overwrite=false` to require a new filename. A move refuses an occupied destination. [History](../backend/app/runtime/run_history.py) tracks moves and deletions in order, verifies the remaining files and saves a link for each final path.
4. The [API](../backend/app/features/agent_outputs/routes.py) looks up the output by ID through the signed-in account’s agent. [Storage checks](../backend/app/features/agent_outputs/storage.py) compare the path with the account, execution and linked action before preview, download or deletion. A download uses the actual filename. A missing file returns 404 on download even when a saved excerpt is available for preview.

## Existing installations

Back up the database, uploads and outputs together before upgrading. No schema change or file move is required. Keep the original storage location for absolute paths. The new directory layout reserves `<owner>/runs/<execution UUID>/`. Compatible older records retain their IDs and existing links.

- If several records from the same account refer to one older file, deleting a record removes the physical file only with the final reference. These links show the bytes that remain on disk. Recover a previously overwritten version from a backup.
- An older unscoped file claimed by multiple accounts stays on disk and file operations return 404. Review ownership against a trusted backup before resolving a conflict. Legacy reference checks can scan other output paths. New files use the execution index for deletion checks.
- If removing a file fails, the API returns 409 and keeps the record. If the file is already missing, its owner can remove the stale link. Deleting an output leaves the action history and tool results intact.
- Use a trusted local filesystem. File changes and SQLite commits are separate. An interruption can leave unregistered files or a missing file behind a saved link. Inspect affected runs before retrying. This change provides no retention policy, host-level process isolation or recovery of old file contents.

## Verification

From `backend` run `uv run --locked python -m unittest test.test_output_isolation test.test_run_outcomes test.test_run_history`. The [isolation tests](../backend/test/test_output_isolation.py) use temporary storage, simulated replies, two concurrent agent runs and two accounts. They cover same-name writes, moves, automatic outputs, independent downloads and deletion, older records, Unicode filenames, missing files and storage failures.

The [browser regression](ci.md) opens the output in table and card views, checks the mobile deletion prompt, cancels it and follows the link back to saved evidence. The screenshot uses disposable fixture data.
