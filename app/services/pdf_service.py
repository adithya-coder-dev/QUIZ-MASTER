import os
import io
import pymupdf
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch

class PDFService:
    @staticmethod
    def extract_text_from_pdf(file_path):
        """
        Extract clean text and structure from uploaded PDF using PyMuPDF.
        Accurately identifies scanned PDFs where digital text is absent.
        """
        if not os.path.exists(file_path):
            return {
                'success': False,
                'error': 'FILE_NOT_FOUND',
                'message': 'Uploaded file does not exist on disk.'
            }

        try:
            doc = pymupdf.open(file_path)
            num_pages = len(doc)
            pages_data = []
            full_text_list = []

            for page_index in range(num_pages):
                page = doc[page_index]
                text = page.get_text("text").strip()
                pages_data.append({
                    'page_number': page_index + 1,
                    'char_count': len(text),
                    'text': text
                })
                if text:
                    full_text_list.append(text)

            doc.close()

            combined_text = "\n\n".join(full_text_list).strip()
            is_scanned = len(combined_text) < 25 and num_pages > 0

            return {
                'success': True,
                'num_pages': num_pages,
                'total_characters': len(combined_text),
                'pages': pages_data,
                'extracted_text': combined_text,
                'is_scanned': is_scanned,
                'warning': 'Document appears to be a scanned image with no selectable text layer. OCR capability is required for this PDF.' if is_scanned else None
            }

        except Exception as e:
            return {
                'success': False,
                'error': 'EXTRACTION_ERROR',
                'message': f"Failed to extract PDF content: {str(e)}"
            }

    @staticmethod
    def generate_result_report(quiz_result):
        """
        Generate an official PDF Scorecard & Assessment Report using ReportLab.
        Returns bytes buffer.
        """
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=40,
            leftMargin=40,
            topMargin=40,
            bottomMargin=40
        )

        styles = getSampleStyleSheet()
        
        # Custom styles
        header_style = ParagraphStyle(
            'HeaderStyle',
            parent=styles['Heading1'],
            fontSize=22,
            leading=26,
            textColor=colors.HexColor('#0a0f1d'),
            alignment=1, # Center
            fontName='Helvetica-Bold'
        )

        sub_style = ParagraphStyle(
            'SubStyle',
            parent=styles['Normal'],
            fontSize=11,
            leading=14,
            textColor=colors.HexColor('#3b82f6'),
            alignment=1,
            fontName='Helvetica-Bold'
        )

        cell_title = ParagraphStyle(
            'CellTitle',
            parent=styles['Normal'],
            fontSize=10,
            leading=12,
            textColor=colors.HexColor('#475569'),
            fontName='Helvetica'
        )

        cell_value = ParagraphStyle(
            'CellValue',
            parent=styles['Normal'],
            fontSize=11,
            leading=14,
            textColor=colors.HexColor('#0f172a'),
            fontName='Helvetica-Bold'
        )

        story = []

        # App Brand Header
        story.append(Paragraph("QUIZ MASTER", sub_style))
        story.append(Paragraph("Official Examination Scorecard", header_style))
        story.append(Spacer(1, 10))
        story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#3b82f6'), spaceAfter=15))

        # Student & Exam Info Table
        quiz = quiz_result.quiz
        student = quiz_result.student
        attempt = quiz_result.attempt

        meta_data = [
            [
                Paragraph("Student Name", cell_title),
                Paragraph(student.full_name, cell_value),
                Paragraph("Examination Date", cell_title),
                Paragraph(quiz_result.completed_at.strftime("%B %d, %Y %H:%M UTC"), cell_value)
            ],
            [
                Paragraph("Student Email", cell_title),
                Paragraph(student.email, cell_value),
                Paragraph("Subject", cell_title),
                Paragraph(quiz.subject, cell_value)
            ],
            [
                Paragraph("Quiz Title", cell_title),
                Paragraph(quiz.title, cell_value),
                Paragraph("Attempt Status", cell_title),
                Paragraph(attempt.status.upper(), cell_value)
            ]
        ]

        meta_table = Table(meta_data, colWidths=[1.3*inch, 2.3*inch, 1.4*inch, 2.2*inch])
        meta_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('TOPPADDING', (0,0), (-1,-1), 8),
            ('BOTTOMPADDING', (0,0), (-1,-1), 8),
            ('LEFTPADDING', (0,0), (-1,-1), 10),
            ('RIGHTPADDING', (0,0), (-1,-1), 10),
        ]))
        story.append(meta_table)
        story.append(Spacer(1, 20))

        # Performance Metric Summary Table
        pass_color = colors.HexColor('#16a34a') if quiz_result.is_passed else colors.HexColor('#dc2626')
        result_status_text = "PASSED" if quiz_result.is_passed else "DID NOT PASS"

        status_style = ParagraphStyle(
            'StatusStyle',
            parent=styles['Heading2'],
            fontSize=16,
            leading=18,
            textColor=pass_color,
            alignment=1,
            fontName='Helvetica-Bold'
        )

        score_style = ParagraphStyle(
            'ScoreStyle',
            parent=styles['Heading1'],
            fontSize=26,
            leading=30,
            textColor=colors.HexColor('#0a0f1d'),
            alignment=1,
            fontName='Helvetica-Bold'
        )

        summary_data = [
            [
                Paragraph("Final Score", cell_title),
                Paragraph("Percentage", cell_title),
                Paragraph("Pass Requirement", cell_title),
                Paragraph("Evaluation Outcome", cell_title)
            ],
            [
                Paragraph(f"{quiz_result.score_obtained} / {quiz_result.maximum_score}", score_style),
                Paragraph(f"{quiz_result.percentage:.1f}%", score_style),
                Paragraph(f"≥ {quiz.pass_marks} marks", cell_value),
                Paragraph(result_status_text, status_style)
            ]
        ]

        summary_table = Table(summary_data, colWidths=[1.8*inch, 1.8*inch, 1.8*inch, 1.8*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f1f5f9')),
            ('BACKGROUND', (0,1), (-1,1), colors.HexColor('#ffffff')),
            ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
            ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
            ('ALIGN', (0,0), (-1,-1), 'CENTER'),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('TOPPADDING', (0,0), (-1,-1), 12),
            ('BOTTOMPADDING', (0,0), (-1,-1), 12),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 20))

        # Detailed Question Breakdown Table
        breakdown_data = [
            [
                Paragraph("<b>Total Questions</b>", cell_title),
                Paragraph("<b>Answered</b>", cell_title),
                Paragraph("<b>Correct</b>", cell_title),
                Paragraph("<b>Incorrect</b>", cell_title),
                Paragraph("<b>Unanswered</b>", cell_title),
            ],
            [
                Paragraph(str(quiz_result.total_questions), cell_value),
                Paragraph(str(quiz_result.answered_questions), cell_value),
                Paragraph(f"<font color='#16a34a'>{quiz_result.correct_answers}</font>", cell_value),
                Paragraph(f"<font color='#dc2626'>{quiz_result.incorrect_answers}</font>", cell_value),
                Paragraph(str(quiz_result.unanswered_questions), cell_value),
            ]
        ]
        breakdown_table = Table(breakdown_data, colWidths=[1.44*inch]*5)
        breakdown_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
            ('ALIGN', (0,0), (-1,-1), 'CENTER'),
            ('TOPPADDING', (0,0), (-1,-1), 8),
            ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ]))
        story.append(breakdown_table)
        story.append(Spacer(1, 30))

        # Verification Footer
        footer_style = ParagraphStyle(
            'FooterStyle',
            parent=styles['Normal'],
            fontSize=8,
            textColor=colors.HexColor('#94a3b8'),
            alignment=1
        )
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#e2e8f0'), spaceAfter=10))
        story.append(Paragraph(f"Quiz Master Assessment Engine • System Verification Attempt ID: {attempt.id} • Generated automatically from persistent database records.", footer_style))

        doc.build(story)
        buffer.seek(0)
        return buffer
