"""Real PDF extraction and page citations with disposable owner and peer workspaces."""
from io import BytesIO
import json
from pathlib import Path
import subprocess
from time import monotonic
from unittest.mock import patch

from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from app.connectors import pdf_text, pdf_worker, uploads
from app.runtime.agent_runtime import AgentRuntime
from database.models import AgentAction
from test.test_document_search import DocumentFixture


def sample_pdf(pages=("Project Atlas", "Design signs off before the launch window.", None), password=None):
    data = BytesIO()
    doc = Canvas(data, encrypt=password)
    for text in pages:
        if text is None:
            doc.drawInlineImage(Image.new("RGB", (20, 20), "blue"), 60, 600)
        else:
            for line, value in enumerate(text.splitlines()):
                doc.drawString(60, 700 - line * 18, value)
        doc.showPage()
    doc.save()
    return data.getvalue()


class PDFSearch(DocumentFixture):
    def setUp(self):
        super().setUp()
        self.pdf = self.upload("Atlas.PDF", sample_pdf())
        self.ids = [self.pdf["id"]]

    def preview(self, source, **changes):
        params = {k: source[k] for k in ("revision", "page", "line", "start")}
        return self.client.get(f"documents/{source['document_id']}/excerpt", params={**params, **changes})

    def test_mixed_search_checks_page_and_owner(self):
        page = self.search("launch", [self.id, *self.ids]).json()
        plain, pdf = page["document_sources"]
        self.assertEqual([hit["citation"] for hit in page["hits"]], ["[D1:L3]", "[D2:P2:L1]"])
        self.assertEqual(page["skipped_pages"], {"D2": [3]})
        self.assertEqual(self.preview(pdf).json()["text"], page["hits"][1]["text"])
        self.assertEqual(self.excerpt(pdf).status_code, 409)
        self.assertEqual(self.preview(plain, page=1).status_code, 409)
        for number in [0, 3, 4, 51]:
            self.assertIn(self.preview(pdf, page=number).status_code, (409, 422))
        self.login("peer")
        with patch.object(pdf_text, "extract") as parser:
            self.assertEqual(self.preview(pdf).status_code, 409)
            self.assertEqual(self.search("launch", self.ids).status_code, 409)
            parser.assert_not_called()

    def test_pagination_skips_images_without_renumbering(self):
        doc = self.upload("More.pdf", sample_pdf(["launch\n" * 8, None, "final\nlaunch"]))
        ids = [doc["id"]]
        first = self.search("launch", ids).json()
        self.assertEqual(first["skipped_pages"], {"D1": [2]})
        last = self.search("launch", ids, offset=first["next_offset"], resources=first["resources"]).json()
        self.assertEqual(last["hits"][0]["citation"], "[D1:P3:L2]")
        self.assertIsNone(last["next_offset"])
        missing = self.search("absent", ids).json()
        self.assertEqual(missing["message"], uploads.INSUFFICIENT)
        self.assertEqual(missing["skipped_pages"], first["skipped_pages"])

    def test_rejects_unreadable_or_excessive_pdfs_without_partial_results(self):
        for data, message in [
            (sample_pdf([None, ""]), "OCR"),
            (sample_pdf(password="locked"), "Encrypted"),
            (sample_pdf(["small"] * 51), "50 pages"),
            (sample_pdf(["a" * 4500] * 30), "characters"),
            (b"%PDF-bad", "Could not read"),
            (b"x" * (pdf_worker.MAX_BYTES + 1), "4 MiB"),
        ]:
            with self.subTest(message=message):
                doc = self.upload("Other.pdf", data)
                response = self.search("launch", [self.id, doc["id"]])
                self.assertEqual(response.status_code, 409, response.text)
                self.assertIn(message, response.json()["detail"])
                self.assertNotIn("Friday", response.text)

    def test_worker_limits_and_recovery(self):
        with patch.object(pdf_text.subprocess, "run", side_effect=subprocess.TimeoutExpired("private", 8)) as run:
            with self.assertRaises(pdf_text.Unavailable):
                pdf_text.extract(b"", monotonic() - 1)
            run.assert_not_called()
            response = self.search("launch", self.ids)
            self.assertEqual(response.status_code, 409)
            self.assertNotIn("private", response.text)
        with pdf_text.WORKERS, pdf_text.WORKERS:
            self.assertIn("busy", self.search("launch", self.ids).text)
        self.search("launch", self.ids).raise_for_status()

    def test_replacement_during_extraction_discards_results(self):
        extract = pdf_text.extract

        def replace(raw, deadline):
            pages = extract(raw, deadline)
            Path(self.pdf["file_path"]).write_bytes(sample_pdf(["replacement"]))
            return pages

        with patch.object(pdf_text, "extract", replace):
            response = self.search("launch", self.ids)
        self.assertEqual(response.status_code, 409)
        self.assertNotIn("Design", response.text)

    def test_recheck_and_stale_sources_do_not_reparse(self):
        access = self.grant(self.ids)
        with patch.object(pdf_text, "extract", wraps=pdf_text.extract) as parser:
            self.assertEqual(self.health(access.version)["status"], "ok")
            result = self.call(access)
            parser.assert_called_once()
        source, = result["document_sources"]
        with patch.object(pdf_text, "extract") as parser:
            with patch.object(uploads, "PDF_FORMAT", b"changed"):
                self.assertEqual(self.preview(source).status_code, 409)
            Path(self.pdf["file_path"]).write_bytes(sample_pdf(["replacement"]))
            self.assertEqual(self.preview(source).status_code, 409)
            self.assertFalse(self.call(access)["success"])
            self.assertEqual(self.health(access.version)["missing"], 1)
            parser.assert_not_called()

    def test_run_requires_exact_page_and_keeps_only_source_metadata(self):
        self.grant(self.ids)

        def model(messages, **kwargs):
            if len(messages) == 1:
                return json.dumps(dict(tool="documents_search", parameters=dict(query="window")))
            return "FINAL ANSWER: Review with Design [D1:P2:L1]"

        result = AgentRuntime().execute_agent(self.agent, custom_model_caller=model)
        self.assertTrue(result["success"], result)
        with self.sessions() as db:
            action = db.query(AgentAction).one()
            self.assertIn("Review with Design [D1:P2:L1]", action.final_output)
            self.assertIn("OCR", action.final_output)
            self.assertNotIn("window", action.tool_calls)
            calls = json.loads(action.tool_calls)
            detail = self.client.get(f"agents/{self.agent}/actions/{action.id}").json()
        source, = detail["document_sources"]
        self.assertEqual(source["page"], 2)
        self.assertIn("window", self.preview(source).json()["text"])
        for citation in ["[D1:L1]", "[D1:P1:L1]", "[D1:P2:L1] [D1:P3:L1]"]:
            self.assertIn(uploads.INSUFFICIENT, uploads.cited_answer(citation, calls))
