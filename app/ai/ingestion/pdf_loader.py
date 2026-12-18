import io
import re
from dataclasses import dataclass

from pypdf import PdfReader


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    section: str


SECTION_PATTERN = re.compile(
    r"^(?:Section\s+\d+[:.\-\s]+.*|\d+(?:\.\d+)?\s+[A-Z][A-Za-z\s,&-]+)$",
    re.MULTILINE,
)


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def detect_section(text: str, fallback: str = "General") -> str:
    match = SECTION_PATTERN.search(text)
    if match:
        return match.group(0).strip()[:120]
    return fallback


def extract_pdf_pages(file_bytes: bytes) -> list[ExtractedPage]:
    if not file_bytes:
        raise ValueError("Uploaded PDF file is empty.")

    reader = PdfReader(io.BytesIO(file_bytes))
    if len(reader.pages) == 0:
        raise ValueError("PDF contains no pages.")

    pages: list[ExtractedPage] = []
    current_section = "General"
    for idx, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        cleaned = normalize_text(raw_text)
        if not cleaned:
            continue
        current_section = detect_section(cleaned, fallback=current_section)
        pages.append(
            ExtractedPage(
                page_number=idx,
                text=cleaned,
                section=current_section,
            )
        )

    if not pages:
        raise ValueError("No extractable text found in PDF.")
    return pages
