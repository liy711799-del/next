"""
TDD - files/raw 通用二进制 API 测试

覆盖场景：
  TC-RAW-001  .docx → 200 + OOXML Content-Type
  TC-RAW-002  .xlsx → 200 + OOXML Content-Type
  TC-RAW-003  .pdf  → 200 + application/pdf
  TC-RAW-004  disposition=attachment → 含 Content-Disposition: attachment; filename
  TC-RAW-005  超大小 → 400 file_too_large
  TC-RAW-006  不存在 → 404 file_not_found

运行：
  pytest backend/tests/test_files_raw_api.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.main import app  # noqa: E402


def _make_docx(path: Path) -> None:
    from docx import Document

    doc = Document()
    doc.add_paragraph("Hello from Word")
    doc.save(str(path))


def _make_xlsx(path: Path) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    wb.active.append(["Name", "Value"])
    wb.save(str(path))


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    # Bypass auth + workspace layout; map workspace-relative paths into tmp_path.
    monkeypatch.setattr("app.main._verify_project_access", lambda *a, **k: None)
    monkeypatch.setattr("app.main.ensure_workspace_layout", lambda *a, **k: None)
    monkeypatch.setattr(
        "app.main.resolve_path",
        lambda project_id, input_path: tmp_path / str(input_path).lstrip("/"),
    )
    return TestClient(app)


def _url(path: str) -> str:
    return f"/api/projects/proj-test/files/raw"


def test_docx_returns_ooxml(client, tmp_path: Path):
    _make_docx(tmp_path / "report.docx")
    r = client.get(_url("/report.docx"), params={"path": "/report.docx"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert len(r.content) > 0


def test_xlsx_returns_ooxml(client, tmp_path: Path):
    _make_xlsx(tmp_path / "data.xlsx")
    r = client.get(_url("/data.xlsx"), params={"path": "/data.xlsx"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


def test_pdf_content_type(client, tmp_path: Path):
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    r = client.get(_url("/a.pdf"), params={"path": "/a.pdf"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")


def test_attachment_disposition(client, tmp_path: Path):
    _make_docx(tmp_path / "报告.docx")
    r = client.get(
        _url("/报告.docx"),
        params={"path": "/报告.docx", "disposition": "attachment"},
    )
    assert r.status_code == 200
    cd = r.headers.get("content-disposition", "")
    assert "attachment" in cd
    assert "filename" in cd  # ascii filename + filename* (UTF-8) both present


def test_oversize_returns_400(client, tmp_path: Path, monkeypatch):
    monkeypatch.setattr("app.main._RAW_MAX_BYTES", 8)
    (tmp_path / "big.bin").write_bytes(b"x" * 64)
    r = client.get(_url("/big.bin"), params={"path": "/big.bin"})
    assert r.status_code == 400
    assert "file_too_large" in r.text


def test_missing_file_returns_404(client):
    r = client.get(_url("/nope.docx"), params={"path": "/nope.docx"})
    assert r.status_code == 404
