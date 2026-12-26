"""Universal Multi-Input Ingestor for DeckArchitect.

Accepts ANY combination of:
- Tabular data: Excel (.xlsx/.xlsm multi-sheet), CSV/TSV, JSON -> DuckDB Medallion Engine
- Documents: PDF, Word (.docx), existing PowerPoint (.pptx remix), Markdown/TXT/Email (.eml)
- Free-form brief/notes/WhatsApp threads
- Public Web URLs (with strict SSRF protection)
"""

from __future__ import annotations

import email.policy
import html
import io
import ipaddress
import re
import socket
import uuid
from email.parser import BytesParser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from docx import Document
from pptx import Presentation

from app.core.llm_provider import LiveLLMClient
from app.schemas.deck import DeckSourceItem, DuckDbTableSummary
from app.services.duckdb_engine import ingest_tabular_file, profile_deck_tables
from app.services.pii_guardrail import redact_pii

TABULAR_EXTS = {".xlsx", ".xlsm", ".csv", ".tsv", ".json", ".jsonl", ".ndjson"}
DOC_EXTS = {".pdf", ".docx", ".pptx", ".eml", ".txt", ".md"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _is_safe_public_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return False
        host = parsed.hostname.lower()
        if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.endswith(".local"):
            return False
        ip_str = socket.gethostbyname(host)
        ip_obj = ipaddress.ip_address(ip_str)
        return not (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
        )
    except Exception:
        return False


def fetch_public_url_text(url: str) -> tuple[str, str]:
    clean_url = (url or "").strip()
    if not clean_url or not _is_safe_public_url(clean_url):
        return "", ""
    try:
        current_url = clean_url
        resp = None
        with httpx.Client(timeout=12.0, follow_redirects=False) as client:
            for _ in range(3):
                resp = client.get(current_url, headers={"User-Agent": "DeckArchitect-UniversalIngestor/1.0"})
                if resp.is_redirect:
                    next_url = resp.headers.get("Location")
                    if not next_url:
                        break
                    next_url = str(httpx.URL(current_url).join(next_url))
                    if not _is_safe_public_url(next_url):
                        return "", ""
                    current_url = next_url
                else:
                    break
                    
        if not resp or resp.status_code >= 400:
            return "", ""
        html_text = resp.text[:150000]
        title_match = re.search(r"<title[^>]*>(.*?)</title>", html_text, flags=re.IGNORECASE | re.DOTALL)
        title = re.sub(r"\s+", " ", title_match.group(1)).strip()[:120] if title_match else clean_url
        cleaned = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", html_text, flags=re.IGNORECASE | re.DOTALL)
        cleaned = re.sub(r"<[^>]+>", " ", cleaned)
        cleaned = html.unescape(cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned[:20000], title
    except Exception:
        return "", ""


def extract_document_text(filename: str, raw_bytes: bytes, user_creds: dict[str, str] | None = None) -> tuple[str, int, str]:
    """Extract readable text from PDF, DOCX, PPTX, Images, or plain text files."""
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        text_out = []
        page_count = 0
        try:
            import fitz
            doc = fitz.open("pdf", raw_bytes)
            page_count = min(len(doc), 300)
            llm_client = LiveLLMClient()
            can_ocr = llm_client.is_live_ready(user_creds)
            ocr_count = 0
            
            for i in range(page_count):
                page = doc[i]
                page_text = page.get_text("text").strip()
                if len(page_text) < 40 and can_ocr and ocr_count < 15:
                    try:
                        pix = page.get_pixmap(dpi=150)
                        img_bytes = pix.tobytes("png")
                        ocr_text, _ = llm_client.generate_vision_ocr(
                            img_bytes, "image/png", 
                            "Extract all KPI numbers, chart values, table rows, headings, and insights cleanly in structured Markdown.",
                            user_creds
                        )
                        if ocr_text:
                            page_text = ocr_text
                        ocr_count += 1
                    except Exception:
                        pass
                if page_text:
                    text_out.append(f"[Halaman {i+1}]\n{page_text}")
            doc.close()
            return "\n\n".join(text_out)[:45000], max(1, page_count), "pdf"
        except ImportError:
            try:
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(raw_bytes))
                page_count = min(len(reader.pages), 300)
                for idx, page in enumerate(reader.pages[:page_count], start=1):
                    t = (page.extract_text() or "").strip()
                    if t:
                        text_out.append(f"[Halaman {idx}]\n{t}")
                return "\n\n".join(text_out)[:45000], max(1, page_count), "pdf"
            except Exception:
                pass
        return "", 1, "pdf"

    if ext in IMAGE_EXTS:
        llm_client = LiveLLMClient()
        if llm_client.is_live_ready(user_creds):
            try:
                mime_type = "image/png"
                if ext in (".jpg", ".jpeg"): mime_type = "image/jpeg"
                elif ext == ".webp": mime_type = "image/webp"
                ocr_text, _ = llm_client.generate_vision_ocr(
                    raw_bytes, mime_type,
                    "Extract all KPI numbers, chart values, table rows, headings, and insights cleanly in structured Markdown.",
                    user_creds
                )
                if ocr_text:
                    return ocr_text[:45000], 1, "image"
            except Exception:
                pass
        return "[Image attached: filename (enable Live AI BYOK for Vision OCR extraction)]", 1, "image"

    if ext == ".eml":
        msg = BytesParser(policy=email.policy.default).parsebytes(raw_bytes)
        subj = msg.get("subject", "")
        from_ = msg.get("from", "")
        to_ = msg.get("to", "")
        date_ = msg.get("date", "")
        body = msg.get_body(preferencelist=("plain", "html"))
        body_text = body.get_content() if body else ""
        if body and body.get_content_type() == "text/html":
            body_text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", body_text, flags=re.IGNORECASE | re.DOTALL)
            body_text = re.sub(r"<[^>]+>", " ", body_text)
            body_text = html.unescape(body_text)
            body_text = re.sub(r"\s+", " ", body_text).strip()
        out = f"Subject: {subj}\nFrom: {from_}\nTo: {to_}\nDate: {date_}\n\n{body_text}"
        return out[:45000], 1, "email"

    if ext == ".docx":
        doc = Document(io.BytesIO(raw_bytes))
        parts: list[str] = []
        for p in doc.paragraphs:
            if p.text.strip():
                parts.append(p.text.strip())
        for table in doc.tables[:25]:
            for row in table.rows[:40]:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                if any(cells):
                    parts.append(" | ".join(cells))
        text = "\n".join(parts)[:45000]
        return text, max(1, len(text) // 2500 + 1), "docx"

    if ext == ".pptx":
        prs = Presentation(io.BytesIO(raw_bytes))
        slides_text: list[str] = []
        for idx, slide in enumerate(prs.slides[:60], start=1):
            chunks: list[str] = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    t = shape.text_frame.text.strip()
                    if t:
                        chunks.append(t)
                if shape.has_table:
                    for row in shape.table.rows:
                        cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                        if any(cells):
                            chunks.append(" | ".join(cells))
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                note = slide.notes_slide.notes_text_frame.text.strip()
                if note:
                    chunks.append(f"Notes: {note}")
            if chunks:
                slides_text.append(f"[Slide {idx}]\n" + "\n".join(chunks))
        return "\n\n".join(slides_text)[:45000], max(1, len(prs.slides)), "pptx"

    # Plain text / markdown / email / HTML
    decoded = raw_bytes.decode("utf-8-sig", errors="replace").strip()
    if ext in {".html", ".htm"}:
        decoded = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", decoded, flags=re.IGNORECASE | re.DOTALL)
        decoded = re.sub(r"<[^>]+>", " ", decoded)
        decoded = re.sub(r"\s+", " ", decoded).strip()
    return decoded[:45000], max(1, len(decoded) // 2500 + 1), "text"


def ingest_universal_inputs(
    deck_id: str,
    prompt: str = "",
    url: str = "",
    files: list[tuple[str, bytes]] | None = None,
    user_creds: dict[str, str] | None = None,
) -> tuple[list[DeckSourceItem], str, list[DuckDbTableSummary], int]:
    """Process any combination of prompt text, URL, and uploaded files into sources + DuckDB."""
    sources: list[DeckSourceItem] = []
    corpus_parts: list[str] = []
    pii_total = 0

    clean_prompt = (prompt or "").strip()
    if clean_prompt:
        sanitized_res = redact_pii(clean_prompt)
        sanitized_prompt = sanitized_res.sanitized_text
        pii_total += sanitized_res.report.total_redactions
        sources.append(
            DeckSourceItem(
                source_id=f"src-{uuid.uuid4().hex[:8]}",
                filename="User Prompt & Brief",
                source_type="text",
                char_count=len(sanitized_prompt),
                excerpt=sanitized_prompt[:240],
            )
        )
        corpus_parts.append(f"=== USER BRIEF & INSTRUCTIONS ===\n{sanitized_prompt}")

    if url and url.strip():
        url_text, page_title = fetch_public_url_text(url.strip())
        if url_text:
            sanitized_res = redact_pii(url_text)
            sanitized_url_text = sanitized_res.sanitized_text
            pii_total += sanitized_res.report.total_redactions
            sources.append(
                DeckSourceItem(
                    source_id=f"src-{uuid.uuid4().hex[:8]}",
                    filename=page_title or url.strip()[:80],
                    source_type="url",
                    char_count=len(sanitized_url_text),
                    excerpt=sanitized_url_text[:240],
                )
            )
            corpus_parts.append(f"=== WEB SOURCE: {url.strip()} ===\n{sanitized_url_text[:12000]}")
        else:
            sources.append(
                DeckSourceItem(
                    source_id=f"src-{uuid.uuid4().hex[:8]}",
                    filename=url.strip()[:80],
                    source_type="url",
                    char_count=0,
                    excerpt="[Warning: Failed to fetch URL or URL blocked by SSRF protection]",
                )
            )

    used_table_names = set()
    multi_file = len(files or []) > 1

    for filename, raw_bytes in files or []:
        if not filename or not raw_bytes:
            continue
        ext = Path(filename).suffix.lower()

        if ext in TABULAR_EXTS:
            table_names, row_count, excerpt = ingest_tabular_file(
                deck_id, filename, raw_bytes, used_table_names=used_table_names, multi_file=multi_file
            )
            stype = "excel" if ext in {".xlsx", ".xlsm"} else ("csv" if ext in {".csv", ".tsv"} else "json")
            sources.append(
                DeckSourceItem(
                    source_id=f"src-{uuid.uuid4().hex[:8]}",
                    filename=filename,
                    source_type=stype,
                    row_count=row_count,
                    char_count=len(raw_bytes),
                    excerpt=excerpt[:260] or f"Loaded {row_count} rows into DuckDB",
                    table_names=table_names,
                )
            )
            if excerpt:
                corpus_parts.append(f"=== TABULAR DATASET: {filename} ===\n{excerpt}")
        elif ext in DOC_EXTS or ext in IMAGE_EXTS:
            try:
                text, pages, stype = extract_document_text(filename, raw_bytes, user_creds=user_creds)
            except Exception as exc:
                text, pages, stype = f"[Extraction warning for {filename}: {exc}]", 1, "text"
            sanitized_res = redact_pii(text)
            sanitized_text = sanitized_res.sanitized_text
            pii_total += sanitized_res.report.total_redactions
            sources.append(
                DeckSourceItem(
                    source_id=f"src-{uuid.uuid4().hex[:8]}",
                    filename=filename,
                    source_type=stype,
                    page_count=pages,
                    char_count=len(sanitized_text),
                    excerpt=sanitized_text[:240],
                )
            )
            if sanitized_text:
                corpus_parts.append(f"=== DOCUMENT: {filename} ({pages} pages/slides) ===\n{sanitized_text[:16000]}")
        else:
            sources.append(
                DeckSourceItem(
                    source_id=f"src-{uuid.uuid4().hex[:8]}",
                    filename=filename,
                    source_type="text",
                    char_count=0,
                    excerpt=f"[Warning: Unknown binary extension '{ext}' skipped. Provide tabular or doc files.]",
                )
            )

    tables = profile_deck_tables(deck_id)
    for t in tables:
        if t.preview_rows:
            for row_dict in t.preview_rows:
                for k, v in row_dict.items():
                    if isinstance(v, str):
                        row_dict[k] = redact_pii(v).sanitized_text

    combined_corpus = "\n\n".join(corpus_parts)[:120000]
    return sources, combined_corpus, tables, pii_total
