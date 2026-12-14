"""Labeled retrieval cases and boundaries for local source citations."""
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import skipUnless
from unittest.mock import patch
from uuid import UUID
from zipfile import ZipFile

from docx import Document
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen.canvas import Canvas

from app import prepare_embeddings
from app.connectors import document_index, embeddings, pdf_text, pdf_worker, uploads
from app.features.connections import policy
from test.test_document_search import DocumentFixture
from test.test_pdf_search import sample_pdf


def word_file():
    result = BytesIO()
    doc = Document()
    doc.add_heading("Travel policy", level=1)
    doc.add_paragraph("Travel expenses require approval.")
    row = doc.add_table(rows=1, cols=2).rows[0]
    row.cells[0].text = "Budget"
    row.cells[1].text = "Travel approval within five days."
    doc.add_paragraph("Automobiles are parked in the north lot.")
    doc.add_paragraph("Vault").runs[0].font.hidden = True
    doc.sections[0].header.paragraphs[0].text = "Internal header"
    doc.save(result)
    return result.getvalue()


def scanned_pdf():
    image = Image.new("RGB", (1200, 300), "white")
    ImageDraw.Draw(image).text((60, 90), "PROJECT ATLAS", font=ImageFont.load_default(size=90), fill="black")
    data = BytesIO()
    doc = Canvas(data)
    doc.drawString(60, 700, "First page")
    doc.showPage()
    doc.drawInlineImage(image, 30, 450, width=520, height=130)
    doc.showPage()
    doc.save()
    return data.getvalue()


class Retrieval(DocumentFixture):
    def test_docx_heading_table_and_reopen(self):
        item = self.upload("Rules.DOCX", word_file())
        ids = [item["id"]]
        self.assertEqual(self.search("policy", ids).json()["hits"][0]["citation"], "[D1:L1]")
        self.assertFalse(self.search("Vault", ids).json()["hits"])
        self.assertFalse(self.search("Internal header", ids).json()["hits"])
        result = self.search("approval budget", ids, mode="ranked").json()
        self.assertEqual(result["hits"][0]["citation"], "[D1:L3]")
        source = result["document_sources"][0]
        self.assertEqual(self.excerpt(source).json()["text"], "Budget | Travel approval within five days.")
        self.client.put(self.url, json=dict(resources=result["resources"])).raise_for_status()
        access = self.snapshot()
        with self.sessions() as db:
            response = policy.dispatch(db, access, "documents_search", dict(query="budget", mode="ranked"))
        self.assertTrue(response["success"])
        self.assertNotIn("five days", json.dumps(policy.audit(response, access)))
        Path(item["file_path"]).write_bytes(b"changed")
        self.assertEqual(self.excerpt(source).status_code, 409)
        self.assertFalse(self.call(access, mode="ranked")["success"])

    def test_invalid_docx_rejects_selection(self):
        for content in [b"not a zip", b'<!DOCTYPE w [<!ENTITY a "bad">]><w>&a;</w>',
                        b"x" * (pdf_worker.MAX_BYTES + 1)]:
            file = BytesIO()
            with ZipFile(file, "w", compression=8) as archive:
                archive.writestr("word/document.xml", content)
            bad = self.upload("bad.docx", file.getvalue())
            result = self.search("launch", [self.id, bad["id"]])
            self.assertEqual(result.status_code, 409)
            self.assertIn("DOCX", result.text)
            self.assertNotIn("Friday", result.text)

    def test_rank_index_paging_limits_and_deletion(self):
        item = self.upload("rank.md", (("note " * 120 + "deadline\n") + "deadline\n" * 10).encode())
        ids = [item["id"]]
        with patch.object(document_index, "build", wraps=document_index.build) as build:
            first = self.search("deadline", ids, mode="ranked").json()
            last = self.search("deadline", ids, mode="ranked", resources=first["resources"], offset=8).json()
            build.assert_called_once()
        sources = first["document_sources"] + last["document_sources"]
        self.assertEqual([s["line"] for s in sources], [*range(2, 12), 1])
        self.assertIn("deadline", self.excerpt(sources[-1]).json()["text"])
        self.assertEqual(self.search("deadline", ids, mode="other").status_code, 422)
        self.assertEqual(self.search("deadline", ids, mode="ranked", offset=8).status_code, 409)
        self.login("peer")
        self.assertEqual(self.search("deadline", ids, mode="ranked").status_code, 409)
        self.login("owner")
        self.client.delete("documents/" + ids[0]).raise_for_status()
        self.assertFalse(any(key[1] == UUID(ids[0]) for key in document_index._cache))
        self.assertEqual(self.excerpt(sources[0]).status_code, 409)
        too_many = self.upload("lines.txt", b"item\n" * 2050)
        self.assertEqual(self.search("item", [too_many["id"]], mode="ranked").status_code, 409)
        self.assertEqual(self.search("item", [too_many["id"]]).status_code, 200)

    def test_ranked_result_discarded_if_access_changes(self):
        access = self.grant()
        score = document_index.score

        def revoke(*args):
            self.client.delete(self.url).raise_for_status()
            return score(*args)

        with patch.object(document_index, "score", revoke):
            self.assertFalse(self.call(access, mode="ranked")["success"])
        self.assertFalse(self.call(access, mode="semantic")["success"])

    def test_model_setup_respects_network_mode_and_integrity(self):
        from fastapi import HTTPException
        with TemporaryDirectory() as directory, patch.dict(os.environ, WORKBENCH_EMBEDDINGS=directory):
            with patch.dict(os.environ, WORKBENCH_NETWORK_MODE="local-only"), self.assertRaises(HTTPException):
                prepare_embeddings.main()
            artifact = Path(directory) / "model.safetensors"
            artifact.write_bytes(b"unverified")
            with patch.dict(os.environ, WORKBENCH_NETWORK_MODE="connected"), self.assertRaises(ValueError):
                prepare_embeddings.main()
            self.assertEqual(artifact.read_bytes(), b"unverified")

    def test_semantic_threshold_and_setup(self):
        import numpy as np
        with patch.dict(os.environ, WORKBENCH_EMBEDDINGS=""):
            self.assertFalse(self.client.get("documents/search/options").json()["semantic"])
            self.assertEqual(self.search("release", mode="semantic").status_code, 409)
            self.assertTrue(self.search("launch").json()["hits"])

        def encode(texts):
            return np.array([[1, 0] if "launch" in value or value == "release" else [0, 1] for value in texts])

        with patch.object(embeddings, "encode", encode):
            result = self.search("release", mode="semantic").json()
            self.assertTrue(result["hits"][0]["related"])
            self.assertEqual(result["hits"][0]["citation"], "[D1:L3]")
            self.assertNotIn("Keep private", str(result))

    def test_ocr_explicit_permission_and_changed_text(self):
        doc = self.upload("mixed.pdf", sample_pdf(["Welcome", None]))
        ids = [doc["id"]]
        with patch.dict(os.environ, WORKBENCH_TESSERACT=""):
            self.assertEqual(self.search("scan", ids, ocr=True).status_code, 409)
        original = self.search("Welcome", ids).json()
        self.client.put(self.url, json=dict(resources=original["resources"])).raise_for_status()
        access = self.snapshot()
        self.assertFalse(self.call(access, ocr=True)["success"])
        with patch.object(pdf_text, "parse", return_value=([["Welcome"], ["launch scan"]], [2])):
            result = self.search("scan", ids, ocr=True).json()
            self.assertTrue(result["hits"][0]["recognized"])
            self.assertEqual(result["hits"][0]["citation"], "[D1:P2:L1]")
            self.client.put(self.url, json=dict(version=str(access.version), resources=result["resources"])).raise_for_status()
            self.assertFalse(self.call(access)["success"])
            access = self.snapshot()
            response = self.call(access)
            self.assertTrue(response["success"])
            answer = uploads.cited_answer("Check [D1:P2:L1]", [dict(name="documents_search", result=response)])
            self.assertIn("OCR", answer)
            ref = result["document_sources"][0]
            params = {k: ref[k] for k in ("revision", "ocr_revision", "line", "page", "start")}
            path = f"documents/{ids[0]}/excerpt"
            self.assertEqual(self.client.get(path, params=params).json()["text"], "launch scan")
        with patch.object(pdf_text, "parse", return_value=([["Welcome"], ["changed"]], [2])):
            self.assertEqual(self.client.get(path, params=params).status_code, 409)
            self.assertFalse(self.call(access)["success"])
            self.assertEqual(self.health(access.version)["missing"], 1)

    def test_render_only_missing_pages(self):
        raw = scanned_pdf()
        with patch.dict(os.environ, WORKBENCH_TESSERACT="fixture"), patch.object(
            subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout=b"PROJECT ATLAS")
        ) as run:
            result = pdf_worker.parse(raw, "ocr")
            self.assertEqual(result["recognized"], [2])
            run.assert_called_once()
            self.assertTrue(run.call_args.kwargs["input"].startswith(b"\x89PNG"))
            self.assertEqual(pdf_worker.parse(sample_pdf([None] * 5), "ocr"), pdf_worker.OCR_FAILED)

    @skipUnless(pdf_text.ocr_available(), "Requires local Tesseract with English data")
    def test_real_ocr_page(self):
        doc = self.upload("scan.pdf", scanned_pdf())
        result = self.search("atlas", [doc["id"]], ocr=True)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["hits"][0]["citation"], "[D1:P2:L1]")

    @skipUnless(embeddings.available(), "Requires the pinned local embedding model")
    def test_real_semantic_citations(self):
        lines = ["Automobiles are parked in the north lot.",
                 "The customer can return defective items within two weeks.",
                 "The canine ran through the garden.", "A physician treats patients in a hospital."]
        item = self.upload("examples.txt", "\n".join(lines).encode())
        for i, query in enumerate(["car parking", "refund damaged goods", "dog", "medical doctor"], 1):
            with self.subTest(query=query):
                self.assertFalse(self.search(query, [item["id"]]).json()["hits"])
                result = self.search(query, [item["id"]], mode="semantic").json()
                self.assertEqual(result["hits"][0]["citation"], f"[D1:L{i}]")
                self.assertEqual(self.excerpt(result["document_sources"][0]).json()["text"], lines[i - 1])
        self.assertFalse(self.search("volcano eruption", [item["id"]], mode="semantic").json()["hits"])
