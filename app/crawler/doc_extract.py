from __future__ import annotations

import re
from pathlib import Path


def _text_from_binary(data: bytes, label: str) -> str:
    candidates: list[tuple[int, str]] = []
    for encoding in ("utf-8", "gb18030", "utf-16le"):
        try:
            text = data.decode(encoding, errors="ignore")
        except Exception:
            continue
        runs = re.findall(r"[\u4e00-\u9fffA-Za-z0-9，。；：、（）()《》<>“”\"'.,;:!?/\-_\s]{3,}", text)
        extracted = "\n".join(part.strip() for part in runs if part.strip())
        score = len(extracted) + 2 * sum("\u4e00" <= ch <= "\u9fff" for ch in extracted)
        candidates.append((score, extracted))

    text = max(candidates, default=(0, ""))[1]
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text[:200_000] or f"[{label} text extraction failed: no indexable text found]"


def _binary_text_fallback(path: Path, label: str) -> str:
    try:
        return _text_from_binary(path.read_bytes(), label)
    except Exception as exc:
        return f"[{label} text extraction failed: {exc}]"


def extract_pdf(path: Path) -> str:
    try:
        import fitz

        parts: list[str] = []
        with fitz.open(path) as doc:
            for page in doc:
                parts.append(page.get_text())
        return "\n".join(parts)
    except Exception as exc:
        return f"[PDF text extraction failed: {exc}]"


def extract_docx(path: Path) -> str:
    try:
        from docx import Document

        doc = Document(path)
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    except Exception as exc:
        return f"[DOCX text extraction failed: {exc}]"


def extract_doc(path: Path) -> str:
    try:
        if path.read_bytes()[:2] == b"PK":
            return extract_docx(path)
    except Exception:
        pass

    try:
        import olefile

        with olefile.OleFileIO(path) as ole:
            streams = []
            for name in ("WordDocument", "1Table", "0Table"):
                if ole.exists(name):
                    streams.append(ole.openstream(name).read())
        if streams:
            return _text_from_binary(b"\n".join(streams), "DOC")
    except Exception:
        pass

    return _binary_text_fallback(path, "DOC")


def extract_xlsx(path: Path) -> str:
    try:
        from openpyxl import load_workbook

        wb = load_workbook(path, read_only=True, data_only=True)
        rows: list[str] = []
        for ws in wb.worksheets:
            rows.append(f"Worksheet: {ws.title}")
            for row in ws.iter_rows(values_only=True):
                cells = [str(cell) for cell in row if cell is not None]
                if cells:
                    rows.append(" ".join(cells))
        return "\n".join(rows)
    except Exception as exc:
        return f"[XLSX text extraction failed: {exc}]"


def extract_xls(path: Path) -> str:
    try:
        if path.read_bytes()[:2] == b"PK":
            return extract_xlsx(path)
    except Exception:
        pass

    try:
        import xlrd

        wb = xlrd.open_workbook(str(path), on_demand=True)
        rows: list[str] = []
        for sheet in wb.sheets():
            rows.append(f"Worksheet: {sheet.name}")
            for row_idx in range(sheet.nrows):
                cells = [str(value) for value in sheet.row_values(row_idx) if value not in ("", None)]
                if cells:
                    rows.append(" ".join(cells))
        return "\n".join(rows)
    except Exception:
        return _binary_text_fallback(path, "XLS")


def extract_document_text(path: Path, doc_type: str) -> str:
    doc_type = doc_type.lower()
    if doc_type == "pdf":
        return extract_pdf(path)
    if doc_type == "doc":
        return extract_doc(path)
    if doc_type == "docx":
        return extract_docx(path)
    if doc_type == "xls":
        return extract_xls(path)
    if doc_type == "xlsx":
        return extract_xlsx(path)
    return ""
