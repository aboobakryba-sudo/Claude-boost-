from io import BytesIO

import pytest
from api.document_parsing import DocumentParseError, extract_document_text
from docx import Document
from pptx import Presentation
from pptx.util import Inches


def test_txt_and_markdown_are_decoded() -> None:
    assert extract_document_text("note.md", "Bonjour\n".encode()) == "Bonjour"


def test_word_document_preserves_paragraph_references() -> None:
    document = Document()
    document.add_paragraph("Exigence de sécurité ferroviaire")
    document.add_paragraph("Responsable à confirmer")
    data = BytesIO()
    document.save(data)

    content = extract_document_text("procedure.docx", data.getvalue())

    assert "[Paragraphe 1]" in content
    assert "Exigence de sécurité ferroviaire" in content
    assert "[Paragraphe 2]" in content


def test_powerpoint_document_preserves_slide_references() -> None:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
    shape.text = "Consigne de sécurité"
    data = BytesIO()
    presentation.save(data)

    content = extract_document_text("consignes.pptx", data.getvalue())

    assert "[Slide 1]" in content
    assert "Consigne de sécurité" in content


def test_pdf_reader_extracts_page_references(monkeypatch: pytest.MonkeyPatch) -> None:
    class Page:
        def extract_text(self) -> str:
            return "Risque identifié"

    class Reader:
        is_encrypted = False
        pages = [Page()]

    monkeypatch.setattr("pypdf.PdfReader", lambda stream: Reader())

    content = extract_document_text("analyse.pdf", b"pdf")

    assert content == "[Page 1]\nRisque identifié"


def test_unsupported_and_empty_documents_are_rejected() -> None:
    with pytest.raises(DocumentParseError, match="Format non pris en charge"):
        extract_document_text("notes.doc", b"old word")
    with pytest.raises(DocumentParseError, match="aucun texte"):
        extract_document_text("empty.txt", b" \n")
