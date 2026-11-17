from __future__ import annotations

import re
import shutil
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path

from pypdf import PdfReader


class StudentProfileExtractionError(RuntimeError):
    user_message = "无法从文档识别出生日期"


class DateOfBirthNotFoundError(StudentProfileExtractionError):
    pass


@dataclass(frozen=True)
class StudentProfile:
    date_of_birth: str
    student_age: int
    detection_status: str
    detection_method: str
    detection_confidence: float

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


_DOB_LABEL_PATTERN = re.compile(
    r"(?:date\s+of\s+birth|birth\s*date|d\.?\s*o\.?\s*b\.?)"
    r"\s*(?:[:#]|is)?\s*"
    r"(?P<dob>"
    r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
    r"|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}"
    r")",
    re.IGNORECASE,
)

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%m.%d.%Y",
    "%m/%d/%y",
    "%m-%d-%y",
    "%m.%d.%y",
    "%B %d, %Y",
    "%B %d %Y",
    "%b %d, %Y",
    "%b %d %Y",
)


def _extract_embedded_text(pdf_path: Path) -> str:
    try:
        reader = PdfReader(str(pdf_path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:
        # A missing or damaged text layer can still be handled by local OCR.
        return ""


def _extract_local_ocr_text(pdf_path: Path) -> str:
    if shutil.which("tesseract") is None:
        raise StudentProfileExtractionError(
            "The document is scanned and local OCR is not installed."
        )

    try:
        import fitz
        import pytesseract
        from PIL import Image

        text_parts: list[str] = []
        with fitz.open(pdf_path) as document:
            for page in document:
                pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
                text_parts.append(pytesseract.image_to_string(image, lang="eng"))
        return "\n".join(text_parts)
    except Exception as exc:
        raise StudentProfileExtractionError("Local OCR could not read the PDF.") from exc


def _parse_date(raw_value: str) -> date:
    normalized = re.sub(r"\s+", " ", raw_value.strip())
    for date_format in _DATE_FORMATS:
        try:
            return datetime.strptime(normalized, date_format).date()
        except ValueError:
            continue
    raise StudentProfileExtractionError("The labeled birth date has an unsupported format.")


def _find_labeled_dob(text: str) -> date:
    matches = [_parse_date(match.group("dob")) for match in _DOB_LABEL_PATTERN.finditer(text)]
    unique_dates = set(matches)

    if not unique_dates:
        raise DateOfBirthNotFoundError(StudentProfileExtractionError.user_message)
    if len(unique_dates) > 1:
        raise StudentProfileExtractionError("Multiple conflicting birth dates were found.")
    return unique_dates.pop()


def calculate_age(date_of_birth: date, audit_date: date) -> int:
    return audit_date.year - date_of_birth.year - (
        (audit_date.month, audit_date.day) < (date_of_birth.month, date_of_birth.day)
    )


def extract_student_profile(
    pdf_path: str | Path,
    audit_date: date | None = None,
) -> StudentProfile:
    path = Path(pdf_path)
    if not path.exists():
        raise StudentProfileExtractionError("The uploaded PDF was not found.")

    effective_audit_date = audit_date or date.today()
    embedded_text = _extract_embedded_text(path)
    method = "pdf_text"
    confidence = 1.0

    try:
        date_of_birth = _find_labeled_dob(embedded_text)
    except DateOfBirthNotFoundError:
        ocr_text = _extract_local_ocr_text(path)
        date_of_birth = _find_labeled_dob(ocr_text)
        method = "local_ocr"
        confidence = 0.9

    age = calculate_age(date_of_birth, effective_audit_date)
    if date_of_birth > effective_audit_date or age < 0 or age > 120:
        raise StudentProfileExtractionError("The detected birth date is not plausible.")

    return StudentProfile(
        date_of_birth=date_of_birth.isoformat(),
        student_age=age,
        detection_status="verified",
        detection_method=method,
        detection_confidence=confidence,
    )
