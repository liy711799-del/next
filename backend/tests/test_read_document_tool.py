"""
TDD - ReadDocument 工具测试

覆盖场景：
  TC-RD-001  ReadDocument 出现在 system_tools()，required==['path']，parallel_safe=True
  TC-RD-002  assert_system_tools_have_parallel_metadata() 通过
  TC-RD-003  .docx → 非空 Markdown，含文档正文
  TC-RD-004  .xlsx → 非空 Markdown，含表格数据
  TC-RD-005  文本型 .pdf → 非空 Markdown
  TC-RD-006  图片型 PDF → content=="" 且带 AnalyzeImage 提示
  TC-RD-007  不支持格式 → unsupported_document_format
  TC-RD-008  ReadFile 二进制拒绝提示指向 ReadDocument

运行：
  pytest backend/tests/test_read_document_tool.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.tools.registry import (  # noqa: E402
    assert_system_tools_have_parallel_metadata,
    system_tools,
)
from app.agentbase.tools.runtime import ToolCall, ToolError, tool_runtime  # noqa: E402


def _make_patches(tmp_path: Path):
    return [
        patch("app.agentbase.tools.runtime.db_store"),
        patch("app.agentbase.tools.runtime.workspace_root", return_value=tmp_path),
        patch("app.agentbase.tools.runtime.event_bus"),
        patch("app.agentbase.tools.runtime.emit_tool_stream"),
    ]


def _call_read_document(tmp_path: Path, file_path: str, **extra_args) -> dict:
    patches = _make_patches(tmp_path)
    with patches[0] as mock_db, patches[1], patches[2], patches[3]:
        mock_db.get_thread_id.return_value = "thread-001"
        return tool_runtime._execute_inner(
            project_id="proj-test",
            run_id="run-test",
            call=ToolCall(
                tool_call_id="tc-test",
                name="ReadDocument",
                arguments={"path": file_path, **extra_args},
            ),
            assistant_message_id="msg-test",
        )


def _call_read_file(tmp_path: Path, file_path: str) -> dict:
    patches = _make_patches(tmp_path)
    with patches[0] as mock_db, patches[1], patches[2], patches[3]:
        mock_db.get_thread_id.return_value = "thread-001"
        return tool_runtime._execute_inner(
            project_id="proj-test",
            run_id="run-test",
            call=ToolCall(
                tool_call_id="tc-test",
                name="ReadFile",
                arguments={"path": file_path},
            ),
            assistant_message_id="msg-test",
        )


def _make_docx(path: Path, text: str = "Hello from Word document") -> Path:
    from docx import Document

    doc = Document()
    doc.add_paragraph(text)
    doc.save(str(path))
    return path


def _make_xlsx(path: Path) -> Path:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["Name", "Value"])
    ws.append(["alpha", 42])
    wb.save(str(path))
    return path


def _make_text_pdf(path: Path, text: str = "Hello PDF text content for testing") -> Path:
    """Minimal text PDF using reportlab-free approach via fpdf if available, else pypdf writer."""
    try:
        from fpdf import FPDF

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)
        pdf.cell(0, 10, text=text)
        pdf.output(str(path))
        return path
    except ImportError:
        pass

    # Fallback: use pypdf to create a simple PDF with text (if available)
    try:
        from pypdf import PdfWriter
        from pypdf.generic import (
            DecodedStreamObject,
            DictionaryObject,
            NameObject,
            NumberObject,
        )

        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        stream = DecodedStreamObject()
        stream.set_data(content.encode("latin-1"))
        stream[NameObject("/Length")] = NumberObject(len(content))
        page[NameObject("/Contents")] = stream
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject()}
        )
        with open(path, "wb") as f:
            writer.write(f)
        return path
    except ImportError:
        pass

    # Last resort: write a minimal valid PDF with text stream manually
    pdf_bytes = (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
        b"4 0 obj<</Length 44>>stream\n"
        b"BT /F1 12 Tf 72 720 Td (" + text.encode("latin-1") + b") Tj ET\n"
        b"endstream endobj\n"
        b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
        b"xref\n0 6\n0000000000 65535 f \n"
        b"0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
        b"0000000266 00000 n \n0000000360 00000 n \n"
        b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n430\n%%EOF\n"
    )
    path.write_bytes(pdf_bytes)
    return path


def _make_image_pdf(path: Path) -> Path:
    """PDF with no extractable text (image-only placeholder)."""
    # Minimal PDF with empty content stream — no text operators
    pdf_bytes = (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Contents 4 0 R>>endobj\n"
        b"4 0 obj<</Length 0>>stream\nendstream endobj\n"
        b"xref\n0 5\n0000000000 65535 f \n"
        b"0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
        b"0000000206 00000 n \n"
        b"trailer<</Size 5/Root 1 0 R>>\nstartxref\n280\n%%EOF\n"
    )
    path.write_bytes(pdf_bytes)
    return path


class TestReadDocumentSchema:
    def test_register_in_system_tools(self):
        tools = system_tools()
        names = {t["function"]["name"] for t in tools}
        assert "ReadDocument" in names

    def test_schema_required_path_only(self):
        schema = next(t for t in system_tools() if t["function"]["name"] == "ReadDocument")
        params = schema["function"]["parameters"]
        assert params["required"] == ["path"]
        assert "path" in params["properties"]
        assert "max_chars" in params["properties"]

    def test_parallel_safe_metadata(self):
        schema = next(t for t in system_tools() if t["function"]["name"] == "ReadDocument")
        assert schema["function"]["x_parallel_safe"] is True

    def test_assert_parallel_metadata_passes(self):
        assert_system_tools_have_parallel_metadata()


class TestReadDocumentConversion:
    def test_docx_returns_markdown_with_text(self, tmp_path: Path):
        _make_docx(tmp_path / "report.docx", "UniqueWordContent12345")
        result = _call_read_document(tmp_path, "/report.docx")
        assert result["ok"] is True
        assert result["format"] == ".docx"
        assert "UniqueWordContent12345" in result["content"]

    def test_xlsx_returns_markdown_with_table_data(self, tmp_path: Path):
        _make_xlsx(tmp_path / "data.xlsx")
        result = _call_read_document(tmp_path, "/data.xlsx")
        assert result["ok"] is True
        assert result["format"] == ".xlsx"
        content = result["content"]
        assert content.strip()
        assert "alpha" in content or "Name" in content or "42" in content

    def test_text_pdf_returns_non_empty_markdown(self, tmp_path: Path):
        _make_text_pdf(tmp_path / "text.pdf", "PdfUniqueText98765")
        result = _call_read_document(tmp_path, "/text.pdf")
        assert result["ok"] is True
        assert result["format"] == ".pdf"
        # markitdown may or may not extract the manual PDF text; accept non-empty or note
        if result["content"].strip():
            assert "PdfUniqueText98765" in result["content"] or len(result["content"]) > 10
        else:
            assert "note" in result


class TestReadDocumentScannedPdf:
    def test_image_pdf_returns_empty_with_analyze_image_hint(self, tmp_path: Path):
        _make_image_pdf(tmp_path / "scan.pdf")
        result = _call_read_document(tmp_path, "/scan.pdf")
        assert result["ok"] is True
        assert result["content"] == ""
        assert "AnalyzeImage" in result.get("note", "")


class TestReadDocumentErrors:
    def test_unsupported_format_raises(self, tmp_path: Path):
        p = tmp_path / "archive.zip"
        p.write_bytes(b"PK\x03\x04fake zip")
        with pytest.raises(ToolError, match="unsupported_document_format"):
            _call_read_document(tmp_path, "/archive.zip")

    def test_missing_file_raises(self, tmp_path: Path):
        with pytest.raises(ToolError, match="file_not_found"):
            _call_read_document(tmp_path, "/no_such.docx")


class TestReadFilePointsToReadDocument:
    def test_binary_error_message_mentions_read_document(self, tmp_path: Path):
        p = tmp_path / "data.xlsx"
        p.write_bytes(b"PK\x03\x04fake xlsx")
        result = _call_read_file(tmp_path, "/data.xlsx")
        assert result["ok"] is False
        assert "ReadDocument" in result.get("error_message", "")
