"""Tests for OOXML repack, trap audits, and slide checks."""

from __future__ import annotations

import io
import sys
import zipfile
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ooxml_delivery  # noqa: E402


DOCUMENT = """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:v="urn:schemas-microsoft-com:vml">
  <w:p>
    <w:pPr><w:keepNext/><w:keepLines w:val="false"/><w:spacing w:before="-10"/><w:cols w:num="9"/></w:pPr>
    <w:r><w:rPr><w:spacing w:val="-20"/><w:w w:val="50"/><w:rFonts w:ascii="Calibri"/></w:rPr><w:t>扭矩■</w:t></w:r>
    <w:r><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="Noto Sans CJK SC"/></w:rPr><w:t>已有</w:t></w:r>
    <w:r><w:t>没有属性的汉字</w:t></w:r>
    <w:r><w:rPr><w:rFonts w:ascii="Calibri"/></w:rPr><w:t>Latin only</w:t></w:r>
  </w:p>
  <w:sectPr><w:cols w:num="2" w:space="720"/></w:sectPr>
  <w:drawing><wp:anchor distT="0"/></w:drawing>
  <w:pict><v:line from="0,0" to="10,0"/><v:polyline points="0,0 10,0"/></w:pict>
</w:document>
"""


def _package(path: Path, parts: dict[str, str], order: list[str] | None = None) -> None:
    names = order if order is not None else list(parts)
    with zipfile.ZipFile(path, "w") as package:
        for name in names:
            package.writestr(name, parts[name])


class OoxmlDeliveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_audit_counts_traps_without_rewriting_paragraph_spacing(self) -> None:
        report = ooxml_delivery.audit_xml(DOCUMENT)
        self.assertEqual(report["black_square_chars"], 1)
        self.assertEqual(report["keepNext"], 1)
        self.assertEqual(report["keepLines"], 0)
        self.assertEqual(report["negative_run_spacing"], 1)
        self.assertEqual(report["condensed_run_scale"], 1)
        self.assertEqual(report["cjk_runs_missing_eastAsia"], 2)
        self.assertEqual(report["two_column_sections"], 1)
        self.assertEqual(report["floating_anchors"], 1)
        self.assertEqual(report["vml_lines"], 1)
        self.assertEqual(report["vml_polylines"], 1)
        cleared = ooxml_delivery.clear_run_compression(DOCUMENT)
        self.assertNotIn('w:val="-20"', cleared)
        self.assertNotIn('w:w w:val="50"', cleared)
        self.assertIn('w:before="-10"', cleared)
        self.assertIn('w:num="9"', cleared)

    def test_east_asia_and_columns(self) -> None:
        updated = ooxml_delivery.ensure_east_asia(DOCUMENT, "Noto Sans CJK SC")
        self.assertGreaterEqual(updated.count('w:eastAsia="Noto Sans CJK SC"'), 3)
        self.assertIn("Latin only", updated)
        latin = updated.split("Latin only")[0]
        self.assertFalse(latin.rstrip().endswith('w:eastAsia="Noto Sans CJK SC"/>Latin'))
        source = "<w:sectPr><w:cols w:num=\"1\"/></w:sectPr>"
        fixed = ooxml_delivery.fix_unintended_two_cols(DOCUMENT, source)
        self.assertIn('<w:cols w:num="1" w:space="720"/>', fixed)
        self.assertIn('w:num="9"', fixed)
        kept = ooxml_delivery.fix_unintended_two_cols(
            DOCUMENT, '<w:cols w:num="2"/>'
        )
        self.assertIn('<w:cols w:num="2" w:space="720"/>', kept)
        with self.assertRaises(ValueError):
            ooxml_delivery.ensure_east_asia(DOCUMENT, 'Bad "Font"')

    def test_repack_puts_content_types_first_and_preserves_bytes(self) -> None:
        src = self.root / "in.docx"
        dst = self.root / "out.docx"
        payload = {
            "word/document.xml": DOCUMENT,
            "[Content_Types].xml": "<Types></Types>",
            "_rels/.rels": "<Relationships></Relationships>",
            "word/media/picture.bin": "not-xml-\x00\x01",
        }
        _package(
            src,
            payload,
            ["word/document.xml", "[Content_Types].xml", "_rels/.rels", "word/media/picture.bin"],
        )
        self.assertEqual(ooxml_delivery.main(["repack", str(src), "-o", str(dst)]), 0)
        with zipfile.ZipFile(dst) as package:
            names = package.namelist()
            self.assertEqual(names[0], "[Content_Types].xml")
            self.assertEqual(names[1], "_rels/.rels")
            self.assertEqual(package.read("word/media/picture.bin"), b"not-xml-\x00\x01")
            self.assertEqual(package.read("word/document.xml").decode("utf-8"), DOCUMENT)

    def test_fix_commands_and_reject_path_escape(self) -> None:
        src = self.root / "in.docx"
        source = self.root / "source.docx"
        dst = self.root / "out.docx"
        _package(
            src,
            {
                "[Content_Types].xml": "<Types/>",
                "word/document.xml": DOCUMENT,
            },
        )
        _package(
            source,
            {"[Content_Types].xml": "<Types/>", "word/document.xml": "<w:document/>"},
        )
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = ooxml_delivery.main(
                ["clear-compression", str(src), "-o", str(dst), "--part", "word/../secret.xml"]
            )
        self.assertEqual(code, 2)
        self.assertIn("word/", stderr.getvalue())
        self.assertFalse(dst.exists())
        self.assertEqual(
            ooxml_delivery.main(
                [
                    "ensure-east-asia",
                    str(src),
                    "-o",
                    str(dst),
                    "--font",
                    "Noto Sans CJK SC",
                ]
            ),
            0,
        )
        with zipfile.ZipFile(dst) as package:
            text = package.read("word/document.xml").decode("utf-8")
            self.assertEqual(package.namelist()[0], "[Content_Types].xml")
        self.assertIn('w:eastAsia="Noto Sans CJK SC"', text)
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(ooxml_delivery.main(["audit", str(src)]), 0)
        self.assertIn("keepNext: 1", stdout.getvalue())
        self.assertIn("does not change the file", stdout.getvalue())

    def test_ppt_text_and_media_diff(self) -> None:
        source = self.root / "source.pptx"
        target = self.root / "target.pptx"
        slide = '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:t>Torque &amp; 25</a:t></p:sld>'
        notes = '<p:notes xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:t>Speaker note</a:t></p:notes>'
        _package(
            source,
            {
                "[Content_Types].xml": "<Types/>",
                "ppt/slides/slide1.xml": slide,
                "ppt/notesSlides/notesSlide1.xml": notes,
                "ppt/media/clip.bin": "same",
                "ppt/media/old.bin": "one",
            },
        )
        _package(
            target,
            {
                "[Content_Types].xml": "<Types/>",
                "ppt/slides/slide1.xml": slide,
                "ppt/notesSlides/notesSlide1.xml": notes,
                "ppt/media/clip.bin": "same",
                "ppt/media/old.bin": "two",
                "ppt/media/new.bin": "extra",
            },
        )
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(ooxml_delivery.main(["ppt-text", str(source)]), 0)
        text = stdout.getvalue()
        self.assertIn("Torque & 25", text)
        self.assertIn("Speaker note", text)
        self.assertIn("ppt/notesSlides/notesSlide1.xml", text)
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = ooxml_delivery.main(["media-diff", str(source), str(target)])
        self.assertEqual(code, 1)
        diff = stdout.getvalue()
        self.assertIn("unchanged: 1", diff)
        self.assertIn("ppt/media/old.bin", diff)
        self.assertIn("ppt/media/new.bin", diff)
        self.assertNotIn("missing: none\n- ", diff)


if __name__ == "__main__":
    unittest.main()
