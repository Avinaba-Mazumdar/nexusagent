"""Document ingestion with LlamaIndex: PDF or Markdown -> DocumentChunk rows."""

import io
import re
from collections.abc import Mapping
from typing import cast
from uuid import UUID, uuid5

from llama_index.core import Document as LIDocument
from llama_index.core.node_parser import MarkdownNodeParser, SentenceSplitter
from pypdf import PdfReader

from app.core.security_guardrails import (
    WITHHELD_PASSAGE,
    screen_passage,
    scrub_sensitive_information,
)
from app.db.models import DocumentChunk

MAX_TABLE_CHUNK_CHARS = 1150

_splitter = SentenceSplitter(chunk_size=512, chunk_overlap=64)
_markdown = MarkdownNodeParser()
_TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")
_LEADING_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def _contextual_prefix(
    filename: str,
    header_path: list[str],
    page: object = None,
) -> str:
    """Build a short structural prefix so embeddings and keyword indexes preserve provenance."""
    parts = [f"Source: {filename}"]
    if header_path:
        parts.append(f"Section: {' > '.join(header_path)}")
    if page is not None:
        parts.append(f"Page: {page}")
    return f"[{' | '.join(parts)}]"


def _split_markdown_segments(text: str) -> list[tuple[bool, str]]:
    """Split markdown text into contiguous (is_table, content) segments."""
    lines = text.splitlines()
    segments: list[tuple[bool, str]] = []
    prose_buf: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if "|" in line and i + 1 < len(lines) and _TABLE_SEPARATOR_RE.match(lines[i + 1]):
            if prose_buf:
                prose_text = "\n".join(prose_buf).strip()
                if prose_text:
                    segments.append((False, prose_text))
                prose_buf.clear()

            table_lines = [line, lines[i + 1]]
            i += 2
            while i < len(lines) and lines[i].strip() and "|" in lines[i]:
                table_lines.append(lines[i])
                i += 1
            segments.append((True, "\n".join(table_lines)))
            continue

        prose_buf.append(line)
        i += 1

    if prose_buf:
        prose_text = "\n".join(prose_buf).strip()
        if prose_text:
            segments.append((False, prose_text))
    return segments


def _split_table_preserving_headers(table_text: str, budget_chars: int) -> list[str]:
    """Split a Markdown pipe table only on row boundaries, repeating the header on every chunk."""
    lines = [ln for ln in table_text.splitlines() if ln.strip()]
    if len(lines) <= 2:
        return [table_text.strip()] if table_text.strip() else []

    header_block = f"{lines[0]}\n{lines[1]}"
    rows = lines[2:]
    chunks: list[str] = []
    current_rows: list[str] = []
    current_len = len(header_block)

    for row in rows:
        addition = len(row) + 1
        if current_rows and current_len + addition > budget_chars:
            chunks.append(f"{header_block}\n" + "\n".join(current_rows))
            current_rows = [row]
            current_len = len(header_block) + addition
        else:
            current_rows.append(row)
            current_len += addition

    if current_rows:
        chunks.append(f"{header_block}\n" + "\n".join(current_rows))
    return chunks


def _pdf_documents(data: bytes, filename: str) -> list[LIDocument]:
    reader = PdfReader(io.BytesIO(data))
    docs: list[LIDocument] = []
    for i, page in enumerate(reader.pages, start=1):
        text = scrub_sensitive_information(page.extract_text() or "")
        if text.strip():
            docs.append(LIDocument(text=text, metadata={"filename": filename, "page": i}))
    return docs


def _node_header_path(
    raw_content: str, meta: Mapping[str, object] | dict[str, object]
) -> list[str]:
    """Combine LlamaIndex's parent header_path with the section's own leading heading."""
    header = cast(object, meta.get("header_path", ""))
    header_path = [h for h in str(header).split("/") if h]
    first_line = raw_content.splitlines()[0].strip() if raw_content else ""
    heading_match = _LEADING_HEADING_RE.match(first_line)
    if heading_match:
        heading = heading_match.group(2).strip()
        if heading and (not header_path or header_path[-1] != heading):
            header_path.append(heading)
    return header_path


def _markdown_chunk_entries(data: bytes, filename: str) -> list[tuple[str, dict[str, object]]]:
    text = scrub_sensitive_information(data.decode("utf-8-sig"), preserve_lines=True)
    md_nodes = _markdown.get_nodes_from_documents(
        [LIDocument(text=text, metadata={"filename": filename})]
    )
    entries: list[tuple[str, dict[str, object]]] = []
    for node in md_nodes:
        raw_content = node.get_content().strip()
        if not raw_content:
            continue
        meta = dict(node.metadata)
        header_path = _node_header_path(raw_content, meta)
        meta["header_path"] = "/" + "/".join(header_path) + "/" if header_path else ""
        prefix = _contextual_prefix(filename, header_path)
        table_budget = max(MAX_TABLE_CHUNK_CHARS - len(prefix) - 1, 300)

        for is_table, segment in _split_markdown_segments(raw_content):
            if is_table:
                for table_chunk in _split_table_preserving_headers(segment, table_budget):
                    entries.append((table_chunk, meta))
            else:
                prose_nodes = _splitter.get_nodes_from_documents(
                    [LIDocument(text=segment, metadata=meta)]
                )
                for p_node in prose_nodes:
                    p_text = p_node.get_content().strip()
                    if p_text:
                        entries.append((p_text, dict(p_node.metadata)))
    return entries


def build_chunks(
    data: bytes,
    filename: str,
    document_id: UUID,
    chunk_id_namespace: UUID | None = None,
) -> list[DocumentChunk]:
    if filename.lower().endswith(".pdf"):
        pdf_nodes = _splitter.get_nodes_from_documents(_pdf_documents(data, filename))
        raw_entries: list[tuple[str, dict[str, object]]] = [
            (n.get_content().strip(), dict(n.metadata))
            for n in pdf_nodes
            if n.get_content().strip()
        ]
    else:
        raw_entries = _markdown_chunk_entries(data, filename)

    chunks: list[DocumentChunk] = []
    for raw_content, raw_meta in raw_entries:
        header = cast(object, raw_meta.get("header_path", ""))
        header_path = [h for h in str(header).split("/") if h]
        page = cast(object, raw_meta.get("page"))
        prefix = _contextual_prefix(filename, header_path, page)
        contextual = (
            raw_content if raw_content.startswith("[Source:") else f"{prefix}\n{raw_content}"
        )

        safe, _reason = screen_passage(contextual)
        # A matching passage is stored as a placeholder and is not embedded by the callers.
        content = safe if safe is not None else WITHHELD_PASSAGE
        meta: dict[str, object] = {
            "filename": filename,
            "headerPath": header_path,
            "page": page,
        }
        chunk = DocumentChunk(
            document_id=document_id,
            chunk_index=len(chunks),
            content=content,
            metadata=meta,
        )
        if chunk_id_namespace is not None:
            chunk.id = uuid5(chunk_id_namespace, str(chunk.chunk_index))
        chunks.append(chunk)
    return chunks


def chunks_to_embed(chunks: list[DocumentChunk]) -> list[DocumentChunk]:
    """Passages that may be embedded. Withheld injection passages are stored without a vector."""
    return [chunk for chunk in chunks if chunk.content != WITHHELD_PASSAGE]
