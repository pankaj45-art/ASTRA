"""Astra Agent — knowledge base (document Q&A / RAG).

Upload PDF / DOCX / TXT / MD files, and Astra answers questions from them.
Fully local: documents are chunked, embedded with nomic-embed-text and stored
in SQLite. Search is plain cosine similarity — zero API cost.

Supported formats:
  .pdf  → pypdf text extraction (needs a text layer; scanned PDFs won't work)
  .docx → python-docx (paragraphs + tables)
  .txt/.md/.py/.json/.csv/.log → plain UTF-8 text
"""
import io
import logging
import re

from .memory import _cosine

log = logging.getLogger("astra.knowledge")

MAX_FILE_BYTES = 25 * 1024 * 1024    # 25 MB per file
MAX_CHUNKS_PER_DOC = 600             # safety cap per document
DEFAULT_CHUNK = 800                  # chars per chunk
DEFAULT_OVERLAP = 100                # chars of overlap between chunks

ALLOWED_EXT = {".pdf", ".docx", ".pptx", ".xlsx", ".csv", ".txt", ".md",
               ".py", ".json", ".log", ".rst", ".html", ".db", ".sqlite"}

# data-ish formats: full raw text is ALSO stored as a dataset for the
# v4.6 data-analysis tools
DATA_EXTS = {".xlsx", ".csv", ".json", ".db", ".sqlite"}


def extract_text(name: str, data: bytes) -> str:
    """Extract plain text from a file. Raises ValueError with a clear message."""
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXT:
        raise ValueError(f"Unsupported file type '{ext or name}'. "
                         f"Supported: {', '.join(sorted(ALLOWED_EXT))}")

    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                pass
        pages = []
        for page in reader.pages:
            try:
                pages.append(page.extract_text() or "")
            except Exception:
                continue
        text = "\n\n".join(pages).strip()
        if not text:
            raise ValueError("No text found in this PDF — it may be a scanned "
                             "image PDF. (Scanned PDFs need OCR, which is a "
                             "planned upgrade.)")
        return text

    if ext == ".docx":
        import docx
        d = docx.Document(io.BytesIO(data))
        parts = [p.text for p in d.paragraphs if p.text.strip()]
        for table in d.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        text = "\n".join(parts).strip()
        if not text:
            raise ValueError("This DOCX contains no readable text.")
        return text

    if ext == ".pptx":  # v4.0.0
        from pptx import Presentation
        prs = Presentation(io.BytesIO(data))
        slides = []
        for i, slide in enumerate(prs.slides, 1):
            lines = [f"[Slide {i}]"]
            for shape in slide.shapes:
                if shape.has_text_frame:
                    t = shape.text_frame.text.strip()
                    if t:
                        lines.append(t)
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        cells = [c.text.strip() for c in row.cells]
                        if any(cells):
                            lines.append(" | ".join(cells))
            slides.append("\n".join(lines))
        text = "\n\n".join(slides).strip()
        if not text:
            raise ValueError("This PPTX contains no readable text.")
        return text

    if ext == ".xlsx":  # v4.0.0
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheets = []
        for ws in wb.worksheets:
            rows = []
            for row in ws.iter_rows(values_only=True):
                cells = [("" if c is None else str(c).strip()) for c in row]
                if any(cells):
                    rows.append(" | ".join(cells))
                if len(rows) >= 500:  # safety cap per sheet
                    rows.append("…(sheet truncated)")
                    break
            sheets.append(f"[Sheet: {ws.title}]\n" + "\n".join(rows))
        wb.close()
        text = "\n\n".join(sheets).strip()
        if not text:
            raise ValueError("This XLSX contains no data.")
        return text

    if ext == ".csv":  # v4.0.0 — proper table view
        import csv as csv_mod
        try:
            decoded = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            decoded = data.decode("latin-1")
        rows = list(csv_mod.reader(io.StringIO(decoded)))
        header = rows[0] if rows else []
        body = rows[1:501]
        lines = [" | ".join(str(c).strip() for c in header)]
        lines += [" | ".join(str(c).strip() for c in r) for r in body]
        if len(rows) > 501:
            lines.append("…(rows truncated)")
        text = "\n".join(lines).strip()
        if not text:
            raise ValueError("The CSV file is empty.")
        return text

    if ext in (".db", ".sqlite"):  # v4.6.0 — read SQLite databases
        import sqlite3
        try:
            conn = sqlite3.connect(":memory:")
            conn.deserialize(data)
        except Exception:
            # some .db files are NOT sqlite (e.g. old formats) — try file copy
            import tempfile
            tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
            tmp.write(data)
            tmp.close()
            conn = sqlite3.connect(tmp.name)
        try:
            tables = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            if not tables:
                raise ValueError("This database contains no tables.")
            sheets = []
            for t in tables:
                try:
                    cols = [c[1] for c in conn.execute(
                        f"PRAGMA table_info('{t}')").fetchall()]
                    rows = conn.execute(
                        f"SELECT * FROM '{t}' LIMIT 500").fetchall()
                except Exception:
                    continue
                lines = [f"[Table: {t}]", " | ".join(cols)]
                for r in rows:
                    lines.append(" | ".join("" if c is None else str(c).strip()
                                            for c in r))
                sheets.append("\n".join(lines))
            if not sheets:
                raise ValueError("No readable tables in this database.")
            return "\n\n".join(sheets).strip()
        finally:
            conn.close()

    # plain text formats
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = data.decode("latin-1")
        except UnicodeDecodeError:
            raise ValueError("Could not decode file as text.")
    text = re.sub(r"\r\n?", "\n", text).strip()
    if not text:
        raise ValueError("The file is empty.")
    return text


def chunk_text(text: str, size: int = DEFAULT_CHUNK, overlap: int = DEFAULT_OVERLAP) -> list[str]:
    """Split text into overlapping chunks, preferring paragraph boundaries."""
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) <= size:
        return [text]

    paragraphs = text.split("\n\n")
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if len(para) > size:  # very long paragraph → hard split
            while len(para) > size:
                chunks.append(para[:size])
                para = para[size - overlap:]
            current = para
            continue
        if current and len(current) + len(para) + 2 > size:
            chunks.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para
    if current:
        chunks.append(current)
    return [c.strip() for c in chunks if c.strip()]


async def add_document(db, provider, embed_model, name: str, data: bytes,
                       owner: str = "") -> dict:
    """Extract, chunk, embed and store one document. Returns a summary dict."""
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f"File too large ({len(data) / 1024 / 1024:.1f} MB; max 25 MB)")
    name = name.replace("\\", "/").split("/")[-1][:120] or "document"
    text = extract_text(name, data)

    chunks = chunk_text(text)[:MAX_CHUNKS_PER_DOC]
    if not chunks:
        raise ValueError("No content to index.")

    # Embed chunks in small batches (Ollama accepts one at a time via our provider).
    embeddings: list[list[float] | None] = []
    for i, chunk in enumerate(chunks):
        if not embed_model:
            embeddings.append(None)
            continue
        try:
            embeddings.append(await provider.embed(chunk, embed_model))
        except Exception:
            log.warning("embedding failed for chunk %d of %s", i, name)
            embeddings.append(None)

    doc_id = db.add_document(name, len(data), len(chunks), owner=owner)
    for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
        db.add_chunk(doc_id, idx, chunk, emb)

    # v4.6.0: data files also become analysable datasets
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in DATA_EXTS:
        try:
            db.add_dataset(owner, name, text)
        except Exception:  # noqa: BLE001 — analysis tools still degrade
            log.warning("dataset storage failed for %s", name)

    return {"id": doc_id, "name": name, "size": len(data), "chunks": len(chunks)}


async def search(query: str, db, provider, embed_model: str | None,
                 top_k: int = 4, min_sim: float = 0.15,
                 owner: str = "") -> list[dict]:
    """Semantic search across all uploaded documents."""
    chunks = db.all_chunks(owner)
    if not chunks:
        return []
    if not embed_model:
        return []
    try:
        qvec = await provider.embed(query, embed_model)
    except Exception:
        return []
    return await search_with_vec(qvec, db, top_k, min_sim, owner)


async def search_with_vec(qvec: list[float], db, top_k: int = 4,
                           min_sim: float = 0.15,
                           owner: str = "") -> list[dict]:
    """Semantic search with an already-computed query vector (fast path)."""
    chunks = db.all_chunks(owner)
    if not chunks or not qvec:
        return []
    scored = []
    for c in chunks:
        emb = c.get("embedding")
        if emb is None:
            continue
        scored.append((_cosine(qvec, emb), c["text"], c["name"], c["doc_id"]))
    scored.sort(key=lambda t: t[0], reverse=True)
    return [{"text": text, "source": name, "doc_id": doc_id, "score": round(sim, 3)}
            for sim, text, name, doc_id in scored[:top_k] if sim > min_sim]
