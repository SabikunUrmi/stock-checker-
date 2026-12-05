"""Text extraction and chunking. Pure functions, no I/O beyond reading the uploaded bytes."""
import io
import re
from dataclasses import dataclass

from app.core.exceptions import BusinessRuleError

ALLOWED = {".txt": "text/plain", ".md": "text/markdown", ".pdf": "application/pdf",
           ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
MAX_BYTES = 10 * 1024 * 1024


@dataclass
class Chunk:
    index: int
    text: str
    page: int | None


def extract_pages(data: bytes, ext: str) -> list[tuple[int | None, str]]:
    """Return [(page_number | None, text)]."""
    try:
        if ext in (".txt", ".md"):
            return [(None, data.decode("utf-8", errors="replace"))]
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            return [(i + 1, (p.extract_text() or "")) for i, p in enumerate(reader.pages)]
        if ext == ".docx":
            from docx import Document

            doc = Document(io.BytesIO(data))
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(c.text.strip() for c in row.cells))
            return [(None, "\n\n".join(parts))]
    except BusinessRuleError:
        raise
    except Exception:
        raise BusinessRuleError("The file could not be read. It may be corrupted or password-protected.") from None
    raise BusinessRuleError(f"Unsupported file type '{ext}'. Allowed: {', '.join(ALLOWED)}")


def _clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _split_long(paragraph: str, target: int) -> list[str]:
    """Break an oversized paragraph on sentence ends, then on words."""
    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    out, cur = [], ""
    for s in sentences:
        while len(s) > target:  # a single huge sentence
            cut = s.rfind(" ", 0, target) or target
            out.append((cur + " " + s[:cut]).strip() if cur else s[:cut])
            cur, s = "", s[cut:].strip()
        if len(cur) + len(s) + 1 > target and cur:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def chunk_pages(pages: list[tuple[int | None, str]], target: int = 900, overlap: int = 120) -> list[Chunk]:
    """Paragraph-aware chunks of ~`target` characters with a small word-aligned overlap."""
    chunks: list[Chunk] = []

    def emit(text: str, page):
        text = text.strip()
        if len(text) >= 20:
            chunks.append(Chunk(len(chunks), text, page))

    for page, raw in pages:
        text = _clean(raw)
        if not text:
            continue
        paragraphs = []
        for p in re.split(r"\n\s*\n", text):
            p = p.strip().replace("\n", " ") if not p.lstrip().startswith(("#", "-", "*", "•")) else p.strip()
            paragraphs.extend(_split_long(p, target) if len(p) > target else [p])
        cur = ""
        for p in paragraphs:
            if cur and len(cur) + len(p) + 2 > target:
                emit(cur, page)
                tail = cur[-overlap:]
                tail = tail[tail.find(" ") + 1:] if " " in tail else tail
                cur = f"{tail}\n\n{p}"
            else:
                cur = f"{cur}\n\n{p}" if cur else p
        emit(cur, page)
    return chunks


MEDICAL_ADVICE = re.compile(
    r"\b(dosage(?! form)|dosing|overdos\w*|prescrib\w*|diagnos\w*|contraindicat\w*|"
    r"should i take|can i take|safe to take|is it safe (to|for)|how (much|many) (mg|tablets?|pills?|capsules?|ml)|"
    r"what (medicine|medication|drug|tablet)s? (for|should|can)|side effects? of|drug interaction|"
    r"treat(ment)? (for|of) (my|a|the) \w+|(my|his|her|their|the patient'?s?) (symptoms?|pain|fever|headache|infection))\b",
    re.IGNORECASE)

MEDICAL_REFUSAL = ("I can't help with medical questions such as dosages, prescriptions, diagnoses or treatment. "
                   "Please consult a licensed pharmacist or doctor. I can help with inventory, expiry, purchasing, "
                   "sales and your pharmacy's documented procedures.")


def looks_like_medical_advice(text: str) -> bool:
    return bool(MEDICAL_ADVICE.search(text))
