"""
Step 4.3 — turn raw page text (step 4.2) into clean paragraphs.

Raw PDF text has line breaks wherever the PDF wrapped the line, the same header and
"Page 1 of 2" on every page, words split with a hyphen at the line end, ligatures (ﬁ), invisible
characters and, after OCR, stray symbols. Good chunks (4.4) and good answers (Phase 5) need
sentences and paragraphs instead.

What clean_pages() does, in this order:
1. Characters: Unicode NFC, ligatures → letters, curly quotes → straight, NUL/control/zero-width characters removed,
   special spaces → normal spaces, repeated spaces → one.
2. Repeated headers/footers: a line near the top or bottom that appears on most pages
   (digits ignored, so "Page 3" matches "Page 4"; small OCR differences allowed) is removed.
3. Page numbers: "Page 2 of 5", "- 2 -", "2", "2/5"… at the top or bottom of a page are removed.
4. OCR junk: lines with no letters or digits; a stray | ; ~ at the start or end of a line.
5. Lines → paragraphs: words split by a line-end hyphen are joined, then lines are joined
   unless the line ends a sentence, or the next one starts a heading, list item or "Label:".
6. `continues`: True when the page's last sentence carries on onto the next page, so the
   chunker (4.4) joins them with a space instead of a paragraph break.

Nothing here can know a document's meaning, so the rules are deliberately cautious: when unsure,
a paragraph is split rather than two different paragraphs glued together.
"""

from __future__ import annotations

import difflib
import math
import re
import unicodedata
from dataclasses import dataclass

LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
SPACES = dict.fromkeys(map(ord, "\t      　"), " ")
# Curly quotes → straight, so "months’" (OCR) and "months'" (typed) search the same. ₹, é, Hindi stay.
QUOTES = {ord("‘"): "'", ord("’"): "'", ord("‚"): "'", ord("“"): '"', ord("”"): '"', ord("„"): '"'}
INVISIBLE = dict.fromkeys(map(ord, "­​‌‍⁠﻿"), None)  # soft hyphen, zero-width…

EDGE_LINES = 2  # how many lines at the top and the bottom of a page can be a header/footer
REPEAT_SHARE = 0.6  # a header/footer appears on at least 60% of pages (and at least 2)
FUZZY = 0.9  # OCR may read a header slightly differently on each page

PAGE_NUMBER = re.compile(
    r"^(?:page\s*\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?|p\.\s*\d{1,4}|[-–—]\s*\d{1,4}\s*[-–—]|\d{1,4}(?:\s*/\s*\d{1,4})?)$", re.I
)
STRAY_START = re.compile(r"^[|;¦~`]+\s+")
STRAY_END = re.compile(r"\s+[|;¦~`]+$")

# A new paragraph starts with a clause number + capital ("8. INSPECTION", "8.1 The…"), a bullet, or a
# label like "Tenant:". Not with "(a)" or "(24)": contracts write "two (2) months" mid-sentence, so a
# wrapped line often starts with one. And not with a bare number: "411001 (Pune)" is a wrapped address.
LIST_OR_HEADING = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2})*\.\s+[A-Z(]|\d{1,2}\.\d{1,2}\s+[A-Z(]|[•●▪*\-–]\s)")
LABEL = re.compile(r"^[A-Z][\w .'’()&/-]{0,35}:\s")
SENTENCE_END = re.compile(r"[.?!:;][\"'”’)\]]*$")
# Abbreviations that end with a dot but not a sentence ("Rs. 15,000", "Flat No. 302").
ABBREVIATIONS = {"rs", "no", "nos", "mr", "mrs", "ms", "dr", "st", "ltd", "pvt", "co", "inc", "vs", "viz", "approx", "sr", "jr", "e.g", "i.e", "etc", "cl", "sec", "art", "para", "p", "pp"}  # noqa: E501
# A hyphen at the line end is kept for these first halves ("self-employed", "twenty-four").
KEEP_HYPHEN = {
    "self", "non", "ex", "co", "well", "long", "short", "full", "part", "third", "cross", "lock", "sub", "pre", "post", "anti",
    "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "one", "two", "three", "four", "five",
    "year", "month", "day", "week", "half", "quarter", "multi", "inter", "intra", "semi", "mid",
}  # fmt: skip


@dataclass
class CleanPage:
    page_number: int
    text: str  # paragraphs separated by "\n"
    continues: bool = False  # the last sentence carries on onto the next page


# ---------- 1. characters ----------


def normalize_chars(text: str) -> str:
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    for lig, letters in LIGATURES.items():
        text = text.replace(lig, letters)
    text = text.translate(SPACES).translate(INVISIBLE).translate(QUOTES)
    text = "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch)[0] != "C")  # control chars incl. NUL
    return "\n".join(re.sub(r" {2,}", " ", line).strip() for line in text.split("\n"))


# ---------- 2. + 3. headers, footers, page numbers ----------


def _key(line: str) -> str:
    """Comparable form of a line: lower case, digits → #, single spaces."""
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", line.lower())).strip()


def _edge_indexes(lines: list[str]) -> list[int]:
    filled = [i for i, line in enumerate(lines) if line]
    return sorted(set(filled[:EDGE_LINES] + filled[-EDGE_LINES:]))


def _similar(a: str, b: str) -> bool:
    return a == b or difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= FUZZY


def find_repeated_lines(pages: list[list[str]]) -> list[str]:
    """Keys of lines that sit at a page edge on most pages: headers and footers."""
    if len(pages) < 2:
        return []
    needed = max(2, math.ceil(REPEAT_SHARE * len(pages)))
    per_page = [{_key(lines[i]) for i in _edge_indexes(lines)} for lines in pages]
    repeated: list[str] = []
    for key in {k for keys in per_page for k in keys}:
        if len(key) < 4 or any(_similar(key, r) for r in repeated):
            continue
        if sum(any(_similar(key, k) for k in keys) for keys in per_page) >= needed:
            repeated.append(key)
    return repeated


def strip_edges(lines: list[str], repeated: list[str]) -> list[str]:
    drop = {
        i for i in _edge_indexes(lines) if PAGE_NUMBER.match(lines[i]) or any(_similar(_key(lines[i]), r) for r in repeated)
    }
    return [line for i, line in enumerate(lines) if i not in drop]


# ---------- 4. OCR junk ----------


def drop_junk(lines: list[str]) -> list[str]:
    out = []
    for line in lines:
        line = STRAY_END.sub("", STRAY_START.sub("", line))
        if line and not any(ch.isalnum() for ch in line):
            continue  # "|", ";", "____" — nothing a reader needs
        out.append(line)
    return out


# ---------- 5. lines → paragraphs ----------


def is_heading(line: str) -> bool:
    letters = [ch for ch in line if ch.isalpha()]
    return len(line) <= 80 and len(letters) >= 3 and sum(ch.isupper() for ch in letters) / len(letters) > 0.8


def ends_sentence(line: str) -> bool:
    if line.endswith("_"):
        return True  # a signature line
    if not SENTENCE_END.search(line):
        return False
    last_word = line.rstrip("\"'”’)]").rsplit(" ", 1)[-1].rstrip(".").lower()
    return not (line.rstrip("\"'”’)]").endswith(".") and last_word in ABBREVIATIONS)


def starts_new_paragraph(line: str) -> bool:
    return bool(LIST_OR_HEADING.match(line) or LABEL.match(line)) or is_heading(line)


def join_hyphenated(first: str, second: str) -> str | None:
    """'termi-' + 'nation…' → 'termination…'; 'self-' + 'employed' → 'self-employed'. None if not hyphenated."""
    match = re.search(r"([A-Za-z]+)-$", first)
    if not match or not second[:1].islower():
        return None
    keep = match.group(1).lower() in KEEP_HYPHEN
    return (first if keep else first[:-1]) + second


def to_paragraphs(lines: list[str]) -> list[str]:
    paragraphs: list[str] = []
    current = ""
    for line in lines:
        if not line:  # a blank line always ends the paragraph (OCR output has them)
            if current:
                paragraphs.append(current)
            current = ""
            continue
        if not current:
            current = line
            continue
        hyphenated = join_hyphenated(current, line)
        if hyphenated is not None:
            current = hyphenated
        elif ends_sentence(current) or is_heading(current) or starts_new_paragraph(line):
            paragraphs.append(current)
            current = line
        else:
            current = f"{current} {line}"
    if current:
        paragraphs.append(current)
    return paragraphs


# ---------- all together ----------


def clean_pages(raw_pages: list[str], first_page_number: int = 1) -> list[CleanPage]:
    """Raw text of each page (in order) → cleaned text of each page. Empty pages stay, as ''."""
    pages = [normalize_chars(text).split("\n") for text in raw_pages]
    repeated = find_repeated_lines(pages)
    cleaned = [to_paragraphs(drop_junk(strip_edges(lines, repeated))) for lines in pages]
    return mark_continuations([CleanPage(first_page_number + i, "\n".join(paragraphs)) for i, paragraphs in enumerate(cleaned)])


def mark_continuations(pages: list[CleanPage]) -> list[CleanPage]:
    """Set `continues` where a page's last sentence carries on onto the next page. Works on cleaned text,
    so pages stored in MySQL can be chunked again later (scripts.reindex) without the PDF."""
    for page, following in zip(pages, pages[1:], strict=False):
        last, first = page.text.split("\n")[-1], following.text.split("\n")[0]
        page.continues = bool(last and first and not ends_sentence(last) and not starts_new_paragraph(first))
    return pages
