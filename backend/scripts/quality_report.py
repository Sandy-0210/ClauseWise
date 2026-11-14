"""
Step 4.7 — quality check of document processing (extract → clean → chunk) on the sample contracts.

    .venv/bin/python -m scripts.quality_report            print the report
    .venv/bin/python -m scripts.quality_report --write    also save it to docs/processing-quality.md

What it measures, against samples/ground-truth/*.txt (the exact text each sample was made from):
- WER, word error rate: (words substituted + deleted + inserted) / words in the truth. 0% is perfect.
  Measured on the raw text (header/footer lines dropped, as they aren't in the truth) and after cleaning.
- Key facts: every amount ("Rs. 1,50,000"), date ("1 March 2026"), percentage and period
  ("two (2) months") in the truth, and whether it appears EXACTLY in the cleaned text. For a
  contract these matter most: one wrong digit in a deposit is worse than ten typos elsewhere.
- Paragraphs: share of the truth's paragraphs that cleaning rebuilt exactly.
- Chunks: count, sizes, how many end at a sentence end, how many cross a page break.
- Time per stage (median of 3 runs) and the extra cost of the isolated child process.
- OCR stress test: the typed rental agreement "scanned" again under worse conditions (lower
  resolution, tilt, blur, dust, JPEG compression) to see where OCR starts to fail.
"""

from __future__ import annotations

import argparse
import re
import shutil
import statistics
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

from app.core.config import BACKEND_DIR, get_settings
from app.processing.chunk import chunk_document
from app.processing.clean import clean_pages
from app.processing.extract import extract_pdf
from app.workers.isolated import extract_isolated
from scripts.make_samples import FIXED_DATE, scan_pages

SAMPLES = BACKEND_DIR / "samples"
TRUTH = SAMPLES / "ground-truth"
REPORT = BACKEND_DIR.parent / "docs" / "processing-quality.md"

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
FACT_PATTERNS = [
    re.compile(r"Rs\. ?\d(?:[\d,]*\d)?(?:\.\d+)?"),  # amounts (a trailing comma is punctuation, not part of it)
    re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)? (?:{MONTHS}) \d{{4}}"),  # dates
    re.compile(r"\b\d+(?:\.\d+)?%"),  # percentages
    re.compile(r"\b[a-z-]+ \(\d+\) (?:months?|days?|years?|hours?|weeks?)\b", re.I),  # "two (2) months"
]


# ---------- measures ----------


def edit_distance(a: list[str], b: list[str]) -> int:
    """Levenshtein distance between two word lists (two rows of the classic table)."""
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def wer(truth: str, found: str) -> float:
    words = truth.split()
    return edit_distance(words, found.split()) / max(1, len(words))


def facts(truth: str) -> list[str]:
    found: list[str] = []
    for pattern in FACT_PATTERNS:
        found += [m.group(0) for m in pattern.finditer(truth)]
    return list(dict.fromkeys(found))  # unique, in order


def body_only(text: str) -> str:
    """Raw text without the samples' header and 'Page X of Y' lines (they are not in the truth)."""
    keep = [line for line in text.splitlines() if not line.startswith("SAMPLE (FICTIONAL)")]
    return "\n".join(line for line in keep if not re.fullmatch(r"\s*Page \d+ of \d+\s*", line))


def joined(pages) -> str:
    return "".join(p.text + (" " if p.continues else "\n") for p in pages if p.text).strip()


def median_seconds(fn, runs: int = 3) -> tuple[float, object]:
    times, result = [], None
    for _ in range(runs):
        started = time.perf_counter()
        result = fn()
        times.append(time.perf_counter() - started)
    return statistics.median(times), result


@dataclass
class Row:
    name: str
    pages: int
    ocr_pages: int
    raw_wer: float
    clean_wer: float
    facts_found: int
    facts_total: int
    missed: list[str]
    paragraphs: float
    chunks: int
    chunk_min: int
    chunk_avg: int
    chunk_max: int
    sentence_ends: float
    cross_page: int
    t_extract: float
    t_clean: float
    t_chunk: float
    ocr_conf: float | None


def measure(path: Path, truth_text: str, runs: int = 3) -> Row:
    s = get_settings()
    t_extract, result = median_seconds(lambda: extract_pdf(path, s), runs)
    raw = [p.text for p in result.pages]
    t_clean, pages = median_seconds(lambda: clean_pages(raw), runs)
    t_chunk, chunks = median_seconds(lambda: chunk_document(1, pages, s), runs)
    text = joined(pages)
    wanted = facts(truth_text)
    normalized = re.sub(r"\s+", " ", text)
    missed = [f for f in wanted if f not in normalized]
    truth_paragraphs = truth_text.strip().split("\n")
    produced = set(text.split("\n"))
    sizes = [len(c.content) for c in chunks]
    return Row(
        name=path.stem, pages=result.page_count, ocr_pages=result.ocr_page_count,
        raw_wer=wer(truth_text, body_only("\n".join(raw))), clean_wer=wer(truth_text, text),
        facts_found=len(wanted) - len(missed), facts_total=len(wanted), missed=missed,
        paragraphs=sum(p in produced for p in truth_paragraphs) / len(truth_paragraphs),
        chunks=len(chunks), chunk_min=min(sizes), chunk_avg=round(statistics.mean(sizes)), chunk_max=max(sizes),
        sentence_ends=sum(bool(re.search(r"[.?!:_)\"']$", c.content)) for c in chunks) / len(chunks),
        cross_page=sum(c.page_start != c.page_end for c in chunks),
        t_extract=t_extract, t_clean=t_clean, t_chunk=t_chunk,
        ocr_conf=min((p.ocr_confidence for p in result.pages if p.ocr_confidence is not None), default=None),
    )


# ---------- OCR stress test ----------

STRESS = [
    # name, dpi, extra rotation (degrees), blur radius, dust multiplier, JPEG quality
    ("as in the sample (200 DPI, ±0.8°)", 200, 0.0, 0.0, 1, 70),
    ("low resolution: 150 DPI", 150, 0.0, 0.0, 1, 70),
    ("very low resolution: 100 DPI", 100, 0.0, 0.0, 1, 70),
    ("tilted by 3°", 200, 3.0, 0.0, 1, 70),
    ("blurry (blur 1.2)", 200, 0.0, 1.2, 1, 70),
    ("heavy dust (5×)", 200, 0.0, 0.0, 5, 70),
    ("strong JPEG compression (quality 20)", 200, 0.0, 0.0, 1, 20),
    ("phone-like: 150 DPI, 2°, blur 0.8, JPEG 35", 150, 2.0, 0.8, 2, 35),
]


def degraded_pdf(folder: Path, name: str, dpi: int, rotate: float, blur: float, dust: int, quality: int) -> Path:
    images = []
    for seed in range(dust):  # more dust = the sample's speck pattern laid over itself several times
        pages = scan_pages(SAMPLES / "rental-agreement.pdf", dpi=dpi, seed=7 + seed)
        images = pages if not images else [ImageChops.darker(a, b) for a, b in zip(images, pages, strict=True)]
    out = []
    for image in images:
        if rotate:
            image = image.rotate(rotate, resample=Image.Resampling.BICUBIC, fillcolor=255)
        if blur:
            image = image.filter(ImageFilter.GaussianBlur(blur))
        out.append(image)
    path = folder / f"{re.sub(r'[^a-z0-9]+', '-', name.lower())}.pdf"
    out[0].save(path, "PDF", save_all=True, append_images=out[1:], resolution=dpi, quality=quality,
                creationDate=FIXED_DATE.timetuple(), modDate=FIXED_DATE.timetuple())
    return path


# ---------- report ----------


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def conf(x: float | None) -> str:
    return "—" if x is None else f"{x:.0f}"


def build_report() -> str:
    s = get_settings()
    lines = ["# Document processing — quality report", "",
             "Generated by `backend/scripts/quality_report.py` (step 4.7). Re-run it after changing extraction, cleaning or chunking:",
             "`cd backend && .venv/bin/python -m scripts.quality_report --write`", "",
             f"Settings: OCR `{s.ocr_lang}` at {s.ocr_dpi} DPI with a 3×3 median filter, pages with < {s.ocr_min_chars} letters/digits "
             f"are OCR'd; chunks ≤ {s.chunk_size} characters, {s.chunk_overlap} overlap. "
             f"Tesseract: {'installed' if shutil.which('tesseract') else 'NOT installed (OCR rows missing)'}.", "",
             "## 1. The five samples", "",
             "| Sample | Pages (OCR) | OCR confidence | WER raw → cleaned | Key facts exact | Paragraphs rebuilt "
             "| Chunks (min / avg / max chars) | End at sentence | Cross a page | Extract / clean / chunk |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    misses = []
    for pdf in sorted(SAMPLES.glob("*.pdf")):
        r = measure(pdf, (TRUTH / f"{pdf.stem}.txt").read_text())
        lines.append(
            f"| {r.name} | {r.pages} ({r.ocr_pages}) | {conf(r.ocr_conf)} | {pct(r.raw_wer)} → **{pct(r.clean_wer)}** "
            f"| {r.facts_found}/{r.facts_total} "
            f"| {pct(r.paragraphs)} | {r.chunks} ({r.chunk_min} / {r.chunk_avg} / {r.chunk_max}) | {pct(r.sentence_ends)} "
            f"| {r.cross_page} | {r.t_extract * 1000:.0f} / {r.t_clean * 1000:.1f} / {r.t_chunk * 1000:.1f} ms |")
        misses += [f"- {r.name}: `{m}`" for m in r.missed]
    lines += ["", "WER raw counts the text as pypdf/OCR return it (header and page-number lines left out, line breaks ignored); "
              "WER cleaned is after step 4.3, so it also shows what cleaning removes or joins. OCR confidence is Tesseract's "
              "average word confidence on the worst OCR'd page (— = no OCR needed).", "",
              "Why is service-agreement-mixed worse after cleaning? Its header is printed on page 1 only (page 2 is a scan "
              "without it), so cleaning can't tell it is a header and keeps it: those are the extra words. Paragraphs are "
              "rebuilt 100% and every fact is exact.", ""]
    lines += ["Key facts that were NOT found exactly:", "", *(misses or ["- none"]), ""]

    started = time.perf_counter()
    extract_isolated(SAMPLES / "nda.pdf", s)
    child = time.perf_counter() - started
    direct, _ = median_seconds(lambda: extract_pdf(SAMPLES / "nda.pdf", s))
    lines += ["## 2. Cost of the isolated child process", "",
              f"Extracting `nda.pdf` in the worker's child process took {child * 1000:.0f} ms, versus {direct * 1000:.0f} ms directly: "
              f"about {max(0, child - direct) * 1000:.0f} ms of start-up per document, paid for being able to kill a hung PDF.", ""]

    if shutil.which("tesseract"):
        truth = (TRUTH / "rental-agreement.txt").read_text()
        lines += ["## 3. OCR stress test (rental agreement, scanned again under worse conditions)", "",
                  "| Condition | OCR confidence | WER cleaned | Key facts exact | Missed facts | Extract time |",
                  "|---|---|---|---|---|---|"]
        with tempfile.TemporaryDirectory() as tmp:
            for name, *params in STRESS:
                r = measure(degraded_pdf(Path(tmp), name, *params), truth, runs=1)
                missed = ", ".join(f"`{m}`" for m in r.missed) or "—"
                lines.append(f"| {name} | {conf(r.ocr_conf)} | {pct(r.clean_wer)} | {r.facts_found}/{r.facts_total} | {missed} "
                             f"| {r.t_extract:.1f} s |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--write", action="store_true", help=f"save to {REPORT.relative_to(BACKEND_DIR.parent)}")
    args = parser.parse_args()
    report = build_report()
    print(report)
    if args.write:
        REPORT.write_text(report + "\n")
        print(f"\nSaved {REPORT}")


if __name__ == "__main__":
    main()
