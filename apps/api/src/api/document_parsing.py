from io import BytesIO
from pathlib import Path

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_EXTRACTED_CHARS = 200_000


class DocumentParseError(ValueError):
    pass


def _validated(content: str) -> str:
    content = content.strip()
    if not content:
        raise DocumentParseError("Le document ne contient aucun texte extractible")
    if len(content) > MAX_EXTRACTED_CHARS:
        raise DocumentParseError("Le texte extrait dépasse 200 000 caractères")
    return content


def _text_document(data: bytes) -> str:
    try:
        return _validated(data.decode("utf-8-sig"))
    except UnicodeDecodeError as error:
        raise DocumentParseError("Le fichier TXT/Markdown doit être encodé en UTF-8") from error


def _pdf_document(data: bytes) -> str:
    from pypdf import PdfReader

    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise DocumentParseError("Les PDF chiffrés ne sont pas pris en charge")
        pages: list[str] = []
        for number, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"[Page {number}]\n{text}")
        return _validated("\n\n".join(pages))
    except DocumentParseError:
        raise
    except Exception as error:
        raise DocumentParseError("Impossible de lire ce PDF") from error


def _word_document(data: bytes) -> str:
    from docx import Document

    try:
        document = Document(BytesIO(data))
        sections: list[str] = []
        paragraph_number = 0
        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if text:
                paragraph_number += 1
                sections.append(f"[Paragraphe {paragraph_number}]\n{text}")
        for table_number, table in enumerate(document.tables, start=1):
            rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
            text = "\n".join(row for row in rows if row.strip(" |"))
            if text:
                sections.append(f"[Tableau {table_number}]\n{text}")
        return _validated("\n\n".join(sections))
    except DocumentParseError:
        raise
    except Exception as error:
        raise DocumentParseError("Impossible de lire ce document Word") from error


def _powerpoint_document(data: bytes) -> str:
    from pptx import Presentation

    try:
        presentation = Presentation(BytesIO(data))
        slides: list[str] = []
        for number, slide in enumerate(presentation.slides, start=1):
            texts = [
                shape.text.strip()
                for shape in slide.shapes
                if hasattr(shape, "text") and shape.text and shape.text.strip()
            ]
            if texts:
                slides.append(f"[Slide {number}]\n" + "\n".join(texts))
        return _validated("\n\n".join(slides))
    except DocumentParseError:
        raise
    except Exception as error:
        raise DocumentParseError("Impossible de lire cette présentation PowerPoint") from error


def extract_document_text(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.casefold()
    if suffix in {".txt", ".md", ".markdown"}:
        return _text_document(data)
    if suffix == ".pdf":
        return _pdf_document(data)
    if suffix == ".docx":
        return _word_document(data)
    if suffix == ".pptx":
        return _powerpoint_document(data)
    raise DocumentParseError("Format non pris en charge. Utilisez PDF, DOCX, PPTX, TXT ou Markdown")
