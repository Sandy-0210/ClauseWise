"""
Step 4.4 — split a cleaned document into chunks for RAG (Phase 5).

Why chunks? An answer needs the 3–5 passages that matter, not the whole contract. A chunk of
about 900 characters (≈ 150–200 words, one or two clauses) is small enough to be precise and
big enough to keep a clause's meaning.

How it works:
1. Pages are chunked one by one, except that a page whose last sentence carries on
   (`continues`, step 4.3) is joined to the next with a space, so that sentence stays whole.
   (Step 5.3 made page breaks hard boundaries: before, short pages were packed together.) We remember
   which page every character came from, so each chunk knows its pages (page_start–page_end):
   that is what lets an answer cite "p. 4".
2. Recursive splitting: text longer than CHUNK_SIZE is cut at paragraph breaks; a paragraph
   that is still too long is cut between sentences, then at "; " / ", ", then between words,
   and only as a last resort in the middle of a word. So chunks end at natural boundaries.
3. The pieces are packed, in order, into chunks of at most CHUNK_SIZE characters.
4. Overlap: each chunk starts with up to CHUNK_OVERLAP characters from the end of the
   previous one (from a paragraph, sentence or word start), so a question that matches text right at a
   boundary still finds it with some context.

Each chunk gets a `vector_id`: its id in ChromaDB (Phase 5), the same as in MySQL.
"""

from __future__ import annotations

import bisect
import hashlib
import re
from dataclasses import dataclass

from app.core.config import Settings, get_settings
from app.processing.clean import ABBREVIATIONS, CleanPage, is_heading

# Where to cut, best first. Each pattern matches the gap BETWEEN two pieces.
SEPARATORS = [
    re.compile(r"\n+"),  # paragraphs
    re.compile(r"(?<=[.?!])[\"')\]]*\s+"),  # sentences (abbreviations like "Rs. 15,000" are skipped, see _gaps)
    re.compile(r"(?<=[;,])\s+"),  # clauses
    re.compile(r"\s+"),  # words
]
TOKEN = re.compile(r"\w+|[^\w\s]")


@dataclass
class Chunk:
    chunk_index: int  # 0, 1, 2… in reading order
    content: str
    page_start: int
    page_end: int
    token_count: int
    vector_id: str


def estimate_tokens(text: str) -> int:
    """Words + punctuation marks. Close to what embedding models count; good enough for limits and stats."""
    return len(TOKEN.findall(text))


def make_vector_id(document_id: int, chunk_index: int, content: str) -> str:
    """Stable for the same document and text; different whenever the text changes (fits String(64))."""
    digest = hashlib.sha256(f"{document_id}:{chunk_index}:{content}".encode()).hexdigest()[:32]
    return f"doc{document_id}-c{chunk_index}-{digest}"


# ---------- 1. one text + a character → page map ----------


@dataclass
class _Document:
    text: str
    page_starts: list[int]  # offset where each page's text begins
    page_numbers: list[int]

    def page_at(self, offset: int) -> int:
        return self.page_numbers[bisect.bisect_right(self.page_starts, offset) - 1]


def join_pages(pages: list[CleanPage]) -> _Document:
    text, starts, numbers = "", [], []
    previous_continues = False
    for page in pages:
        if not page.text:
            continue  # blank pages add nothing (and never appear in a page range on their own)
        if text:
            text += " " if previous_continues else "\n"
        starts.append(len(text))
        numbers.append(page.page_number)
        text += page.text
        previous_continues = page.continues
    return _Document(text, starts, numbers)


# ---------- 2. recursive splitting into pieces (start, end) ----------


def _gaps(text: str, level: int, start: int, end: int) -> list[re.Match[str]]:
    """Separator matches in text[start:end]; for sentences, not after an abbreviation ("Rs.", "No.")."""
    matches = list(SEPARATORS[level].finditer(text, start, end))
    if level != 1:
        return matches
    word_before = re.compile(r"([\w.]+)\.[\"')\]]*$")
    keep = []
    for m in matches:
        w = word_before.search(text, max(start, m.start() - 12), m.start())
        if not (w and w.group(1).lower() in ABBREVIATIONS):
            keep.append(m)
    return keep


def _split(text: str, start: int, end: int, size: int, level: int = 0) -> list[tuple[int, int]]:
    if end - start <= size:
        return [(start, end)]
    if level == len(SEPARATORS):  # no boundary left: cut hard
        return [(s, min(s + size, end)) for s in range(start, end, size)]
    pieces, piece_start = [], start
    for match in _gaps(text, level, start, end):
        if match.start() > piece_start:
            pieces.append((piece_start, match.start()))
        piece_start = match.end()
    if piece_start < end:
        pieces.append((piece_start, end))
    if len(pieces) == 1 and pieces[0] == (start, end):  # this separator doesn't occur: try the next one
        return _split(text, start, end, size, level + 1)
    out = []
    for s, e in pieces:
        out.extend(_split(text, s, e, size, level + 1) if e - s > size else [(s, e)])
    return out


# ---------- 3. + 4. packing with overlap ----------


def _overlap_start(text: str, chunk_start: int, chunk_end: int, overlap: int) -> int:
    """Where the next chunk's overlap begins: the best boundary within the last `overlap` characters."""
    window = max(chunk_start, chunk_end - overlap)
    if window >= chunk_end or overlap == 0:
        return chunk_end
    for level in (0, 1, 3):  # a paragraph start, else a sentence start, else a word start
        for match in _gaps(text, level, window, chunk_end):
            if match.end() < chunk_end:
                return match.end()
    return chunk_end


def _pack(text: str, pieces: list[tuple[int, int]], size: int, overlap: int) -> list[tuple[int, int]]:
    chunks: list[tuple[int, int]] = []
    i = 0
    while i < len(pieces):
        start = pieces[i][0]
        if chunks:  # begin with the end of the previous chunk, if the next piece still fits
            ov = _overlap_start(text, *chunks[-1], overlap)
            if ov < chunks[-1][1] and pieces[i][1] - ov <= size:
                start = ov
        end = pieces[i][1]
        i += 1
        first = i - 1
        while i < len(pieces) and pieces[i][1] - start <= size:
            end = pieces[i][1]
            i += 1
        # A heading belongs with the clause below it: don't leave "8. INSPECTION" at the end of a chunk.
        while i < len(pieces) and i - 1 > first and is_heading(text[pieces[i - 1][0]:pieces[i - 1][1]]):
            i -= 1
            end = pieces[i - 1][1]
        chunks.append((start, end))
    return chunks


def page_groups(pages: list[CleanPage]) -> list[list[CleanPage]]:
    """Pages that must be chunked together: a page whose last sentence continues joins the next one.
    Everywhere else a page break is a hard boundary (step 5.3: packing short pages together made
    chunks span up to 6 pages, so citations said "pp. 1–6" and one vector mixed several clauses)."""
    groups: list[list[CleanPage]] = []
    for page in pages:
        if not page.text:
            continue
        if groups and groups[-1][-1].continues:
            groups[-1].append(page)
        else:
            groups.append([page])
    return groups


def chunk_document(document_id: int, pages: list[CleanPage], settings: Settings | None = None) -> list[Chunk]:
    """Cleaned pages → chunks in reading order. A document without any text gives []."""
    s = settings or get_settings()
    chunks: list[Chunk] = []
    for group in page_groups(pages):
        doc = join_pages(group)
        if not doc.text.strip():
            continue
        for start, end in _pack(doc.text, _split(doc.text, 0, len(doc.text), s.chunk_size), s.chunk_size, s.chunk_overlap):
            content = doc.text[start:end].strip()
            if not content:
                continue
            index = len(chunks)
            chunks.append(Chunk(chunk_index=index, content=content, page_start=doc.page_at(start), page_end=doc.page_at(end - 1),
                                token_count=estimate_tokens(content), vector_id=make_vector_id(document_id, index, content)))
    return chunks
