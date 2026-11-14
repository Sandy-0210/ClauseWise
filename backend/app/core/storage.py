"""
Storing uploaded PDFs safely.

Rules (never trust anything the client says about a file):
1. The NAME on disk is random (uuid4 hex). The user's file name is kept only as text for display —
   so a name like "../../app/main.py" or "x.pdf.exe" can never pick where the file lands.
2. The TYPE is decided by the file's first bytes ("magic bytes"): a real PDF starts with "%PDF-".
   The ".pdf" extension and the browser's Content-Type header are both easy to fake.
3. The SIZE is enforced while copying, chunk by chunk — not by trusting the Content-Length header.
4. The file is written to a temporary name first and renamed only after every check passes,
   so a half-written or rejected upload never looks like a real document.
5. Files are never served as static files: they go out only via GET /documents/{id}/file,
   after the ownership check.
"""

import hashlib
import io
import logging
import os
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import BACKEND_DIR, get_settings
from app.core.errors import AppError

logger = logging.getLogger("clausewise")
CHUNK = 1024 * 1024  # copy 1 MB at a time: memory use stays small however big the upload is
PDF_MAGIC = b"%PDF-"


def upload_root() -> Path:
    root = Path(get_settings().upload_dir)
    root = root if root.is_absolute() else BACKEND_DIR / root
    root.mkdir(parents=True, exist_ok=True)
    return root


def max_bytes() -> int:
    return get_settings().max_upload_mb * 1024 * 1024


def path_for(stored_filename: str) -> Path:
    """Only names we generated are accepted (32 hex characters + .pdf): no path tricks possible."""
    stem, _, ext = stored_filename.partition(".")
    if ext != "pdf" or len(stem) != 32 or not all(c in "0123456789abcdef" for c in stem):
        raise ValueError(f"Unexpected stored filename: {stored_filename!r}")
    return upload_root() / stored_filename


@dataclass
class StoredPdf:
    stored_filename: str
    size_bytes: int
    sha256: str
    page_count: int


def _too_large() -> AppError:
    limit = get_settings().max_upload_mb
    return AppError(413, "FILE_TOO_LARGE", f"The file is larger than {limit} MB.", {"max_mb": limit})


def save_pdf(source: BinaryIO) -> StoredPdf:
    """Copy an upload into storage after checking it really is a usable PDF. Raises AppError otherwise."""
    root = upload_root()
    name = f"{uuid.uuid4().hex}.pdf"
    temp = root / f".{name}.part"  # hidden temporary name until every check passes
    digest, size, limit = hashlib.sha256(), 0, max_bytes()
    try:
        with temp.open("wb") as out:
            first = True
            while chunk := source.read(CHUNK):
                if first and not chunk.startswith(PDF_MAGIC):
                    raise AppError(400, "NOT_A_PDF", "This file isn't a PDF (its content doesn't start like one).")
                first = False
                size += len(chunk)
                if size > limit:
                    raise _too_large()
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise AppError(400, "EMPTY_FILE", "The file is empty.")
        page_count = _check_pdf(temp)
        os.chmod(temp, 0o600)  # contracts are private: only the account running the API can read them
        os.replace(temp, root / name)  # atomic rename: the document appears complete or not at all
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return StoredPdf(stored_filename=name, size_bytes=size, sha256=digest.hexdigest(), page_count=page_count)


def _check_pdf(path: Path) -> int:
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise AppError(400, "PDF_PASSWORD_PROTECTED",
                           "This PDF is password-protected. Remove the password (e.g. print it to a new PDF) and upload it again.")
        pages = len(reader.pages)
    except AppError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        logger.info("Rejected damaged PDF: %s", exc)
        raise AppError(400, "PDF_DAMAGED", "This PDF looks damaged and can't be opened.") from None
    if pages == 0:
        raise AppError(400, "PDF_NO_PAGES", "This PDF has no pages.")
    limit = get_settings().max_pdf_pages
    if pages > limit:
        raise AppError(400, "PDF_TOO_MANY_PAGES", f"This PDF has {pages} pages; the limit is {limit}. Split it and upload the parts.")
    return pages


def delete_files(stored_filenames: Iterable[str]) -> None:
    """Called AFTER the database change is committed — a missing file is only a warning, never an error."""
    for name in stored_filenames:
        try:
            path_for(name).unlink(missing_ok=True)
        except (ValueError, OSError):
            logger.warning("Could not delete stored file %r", name, exc_info=True)


def pdf_bytes_for_tests(pages: int = 2, password: str | None = None) -> bytes:
    """A small valid PDF made in memory (used by tests and the live demo)."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)  # A4 in points
    if password:
        writer.encrypt(password)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
