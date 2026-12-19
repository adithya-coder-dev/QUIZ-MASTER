import os
import io
import pymupdf
from app.models import QuizResult, QuizAttempt
from app.services.pdf_service import PDFService
from app.services.exam_engine import ExamEngine

def test_reportlab_scorecard_pdf_generation(app, student_user, sample_quiz):
    with app.app_context():
        attempt, _ = ExamEngine.start_or_resume_attempt(sample_quiz.id, student_user.id)
        result, _ = ExamEngine.submit_and_evaluate(attempt.id, student_user.id)

        pdf_buffer = PDFService.generate_result_report(result)
        pdf_bytes = pdf_buffer.getvalue()

        # PDF files always begin with the magic header %PDF-
        assert pdf_bytes.startswith(b"%PDF-")
        assert len(pdf_bytes) > 500

def test_pymupdf_text_extraction(tmp_path):
    # Create a small valid test PDF document using PyMuPDF
    test_pdf_path = str(tmp_path / "test_notes.pdf")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), "Biology Chapter 3: Cellular Respiration\nATP is synthesized in mitochondria.")
    doc.save(test_pdf_path)
    doc.close()

    # Extract
    extracted = PDFService.extract_text_from_pdf(test_pdf_path)
    assert extracted['success'] is True
    assert extracted['num_pages'] == 1
    assert "Cellular Respiration" in extracted['extracted_text']
    assert "ATP is synthesized" in extracted['extracted_text']
    assert extracted['is_scanned'] is False
