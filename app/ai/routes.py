import hashlib
import os
import json
from werkzeug.utils import secure_filename
from flask import render_template, redirect, url_for, flash, request, jsonify, g, current_app
from app.ai import ai_bp
from app.models import db, Quiz, Question, QuestionOption, QuestionBank, UploadedFile
from app.utils.auth_decorators import role_required, log_audit_event
from app.services.gemini_service import GeminiService
from app.services.pdf_service import PDFService

@ai_bp.route('/')
@role_required('teacher', 'admin')
def hub():
    is_configured = GeminiService.is_configured()
    teacher_quizzes = Quiz.query.filter_by(creator_id=g.user.id).order_by(Quiz.created_at.desc()).all()
    teacher_banks = QuestionBank.query.filter_by(teacher_id=g.user.id).order_by(QuestionBank.created_at.desc()).all()
    uploaded_files = UploadedFile.query.filter_by(uploader_id=g.user.id).order_by(UploadedFile.created_at.desc()).limit(5).all()

    return render_template(
        'ai/hub.html',
        is_configured=is_configured,
        quizzes=teacher_quizzes,
        question_banks=teacher_banks,
        recent_files=uploaded_files,
        model_name=current_app.config.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')
    )


@ai_bp.route('/generate-topic', methods=['POST'])
@role_required('teacher', 'admin')
def generate_topic():
    data = request.get_json() or {}
    topic = data.get('topic', '').strip()
    subject = data.get('subject', '').strip()
    chapter = data.get('chapter', '').strip() or None
    difficulty = data.get('difficulty', 'medium')
    question_types = data.get('question_types')
    force_refresh = bool(data.get('force_refresh', False))
    try:
        count = int(data.get('count', 5))
    except (TypeError, ValueError):
        count = 5

    if not topic or not subject:
        return jsonify({'success': False, 'message': 'Topic and Subject are required.'}), 400

    result = GeminiService.generate_questions_from_topic(
        topic=topic,
        subject=subject,
        difficulty=difficulty,
        num_questions=min(max(count, 1), GeminiService.MAX_QUESTIONS_PER_REQUEST),
        chapter=chapter,
        question_types=question_types,
        force_refresh=force_refresh,
        user_id=g.user.id
    )

    if result.get('success'):
        log_audit_event('ai_generated_questions', 'gemini', None, f'Generated {result.get("count")} questions on {topic} (cached={result.get("cached", False)})')

    return jsonify(result)


@ai_bp.route('/regenerate-question', methods=['POST'])
@role_required('teacher', 'admin')
def regenerate_question():
    data = request.get_json() or {}
    topic = data.get('topic', '').strip()
    subject = data.get('subject', '').strip()
    chapter = data.get('chapter', '').strip() or None
    difficulty = data.get('difficulty', 'medium')
    question_type = data.get('question_type', 'single')
    previous_prompt = data.get('previous_prompt', '').strip() or None

    if not topic or not subject:
        return jsonify({'success': False, 'message': 'Topic and Subject are required to regenerate a question.'}), 400

    result = GeminiService.regenerate_single_question(
        topic=topic,
        subject=subject,
        difficulty=difficulty,
        chapter=chapter,
        question_type=question_type,
        previous_prompt=previous_prompt,
        user_id=g.user.id
    )
    if result.get('success'):
        log_audit_event('ai_regenerated_question', 'gemini', None, f'Regenerated 1 question on {topic}')
    return jsonify(result)


@ai_bp.route('/upload-pdf', methods=['POST'])
@role_required('teacher', 'admin')
def upload_pdf():
    if 'pdf_file' not in request.files:
        return jsonify({'success': False, 'message': 'No PDF file attached.'}), 400

    file = request.files['pdf_file']
    if not file or file.filename == '':
        return jsonify({'success': False, 'message': 'No file selected.'}), 400

    if not file.filename.lower().endswith('.pdf'):
        return jsonify({'success': False, 'message': 'Only PDF files are supported.'}), 400

    file_bytes = file.read()
    file_hash = hashlib.sha256(file_bytes).hexdigest()

    # Reuse previously extracted PDF if identical hash already exists for this user
    existing = UploadedFile.query.filter_by(uploader_id=g.user.id, file_hash=file_hash).first()
    if existing and existing.extracted_text is not None:
        return jsonify({
            'success': True,
            'file_id': existing.id,
            'filename': existing.filename,
            'num_pages': max(1, existing.extracted_text.count('\n\n') // 3),
            'total_characters': len(existing.extracted_text),
            'is_scanned': len(existing.extracted_text.strip()) < 25,
            'reused': True,
            'extracted_text_preview': existing.extracted_text[:1200]
        })

    filename = secure_filename(file.filename)
    upload_dir = current_app.config['UPLOAD_FOLDER']
    os.makedirs(upload_dir, exist_ok=True)
    
    unique_filename = f"{int(g.user.id)}_{file_hash[:12]}_{filename}"
    save_path = os.path.join(upload_dir, unique_filename)
    with open(save_path, 'wb') as out_f:
        out_f.write(file_bytes)

    filesize = len(file_bytes)

    # Extract text using PyMuPDF
    extraction = PDFService.extract_text_from_pdf(save_path)
    if not extraction.get('success'):
        return jsonify(extraction), 400

    # Record in UploadedFile
    record = UploadedFile(
        uploader_id=g.user.id,
        filename=filename,
        filepath=save_path,
        filesize=filesize,
        file_hash=file_hash,
        extracted_text=extraction.get('extracted_text', '')
    )
    db.session.add(record)
    db.session.commit()

    log_audit_event('pdf_uploaded', 'uploaded_file', record.id, f'Uploaded PDF: {filename} ({extraction.get("num_pages")} pages)')

    return jsonify({
        'success': True,
        'file_id': record.id,
        'filename': filename,
        'num_pages': extraction.get('num_pages'),
        'total_characters': extraction.get('total_characters'),
        'is_scanned': extraction.get('is_scanned'),
        'warning': extraction.get('warning'),
        'reused': False,
        'extracted_text_preview': extraction.get('extracted_text', '')[:1200]
    })


@ai_bp.route('/generate-pdf-quiz', methods=['POST'])
@role_required('teacher', 'admin')
def generate_pdf_quiz():
    data = request.get_json() or {}
    file_id = data.get('file_id')
    subject = data.get('subject', 'General Science')
    chapter = data.get('chapter', '').strip() or None
    difficulty = data.get('difficulty', 'medium')
    question_types = data.get('question_types')
    force_refresh = bool(data.get('force_refresh', False))
    try:
        count = int(data.get('count', 5))
    except (TypeError, ValueError):
        count = 5

    uploaded = db.session.get(UploadedFile, file_id)
    if not uploaded or uploaded.uploader_id != g.user.id:
        return jsonify({'success': False, 'message': 'Uploaded file record not found.'}), 404

    if not uploaded.extracted_text or len(uploaded.extracted_text.strip()) < 50:
        return jsonify({
            'success': False,
            'error': 'NO_TEXT',
            'message': 'No selectable text found in this PDF. It may be a scanned image document without an OCR text layer.'
        }), 400

    result = GeminiService.generate_questions_from_document_text(
        extracted_text=uploaded.extracted_text,
        subject=subject,
        difficulty=difficulty,
        num_questions=min(max(count, 1), GeminiService.MAX_QUESTIONS_PER_REQUEST),
        chapter=chapter,
        question_types=question_types,
        force_refresh=force_refresh,
        user_id=g.user.id,
        source_hash=uploaded.file_hash or ''
    )

    if result.get('success'):
        log_audit_event('ai_generated_pdf_quiz', 'gemini', uploaded.id, f'Generated {result.get("count")} questions from PDF {uploaded.filename}')

    return jsonify(result)


@ai_bp.route('/explain-question', methods=['POST'])
@role_required('teacher', 'admin')
def explain_question():
    data = request.get_json() or {}
    prompt = data.get('prompt', '').strip()
    options = data.get('options', [])
    correct_option = data.get('correct_option', '').strip()

    if not prompt or not correct_option:
        return jsonify({'success': False, 'message': 'Prompt and correct option are required.'}), 400

    result = GeminiService.generate_explanation_for_question(
        prompt_text=prompt,
        options_list=options,
        correct_option_text=correct_option,
        user_id=g.user.id
    )
    return jsonify(result)


@ai_bp.route('/save-questions', methods=['POST'])
@role_required('teacher', 'admin')
def save_questions():
    data = request.get_json() or {}
    target_type = data.get('target_type', 'quiz') # 'quiz' or 'bank'
    target_id = data.get('target_id')
    questions = data.get('questions', [])

    if not questions or not target_id:
        return jsonify({'success': False, 'message': 'Target ID and questions array are required.'}), 400

    saved_count = 0

    if target_type == 'quiz':
        quiz = Quiz.query.filter_by(id=target_id, creator_id=g.user.id).first()
        if not quiz:
            return jsonify({'success': False, 'message': 'Quiz not found or unauthorized.'}), 404

        current_order = len(quiz.questions)
        for q_data in questions:
            prompt_text = str(q_data.get('prompt', '')).strip()
            opts = [o for o in q_data.get('options', []) if str(o.get('option_text', '')).strip()]
            if not prompt_text or len(opts) < 2 or not any(o.get('is_correct') for o in opts):
                continue

            current_order += 1
            q = Question(
                quiz_id=quiz.id,
                subject=q_data.get('subject') or quiz.subject,
                chapter=q_data.get('chapter') or quiz.chapter,
                prompt=prompt_text,
                description=q_data.get('description'),
                question_type=q_data.get('question_type', 'single'),
                marks=float(q_data.get('marks', 1.0)),
                difficulty=q_data.get('difficulty', 'medium'),
                explanation=q_data.get('explanation', ''),
                order_num=current_order
            )
            db.session.add(q)
            db.session.flush()

            for opt_idx, opt_data in enumerate(opts):
                opt = QuestionOption(
                    question_id=q.id,
                    option_text=opt_data.get('option_text', '').strip(),
                    is_correct=bool(opt_data.get('is_correct', False)),
                    order_num=opt_idx + 1
                )
                db.session.add(opt)

            saved_count += 1

        quiz.calculate_total_marks()
        db.session.commit()

    elif target_type == 'bank':
        bank = QuestionBank.query.filter_by(id=target_id, teacher_id=g.user.id).first()
        if not bank:
            return jsonify({'success': False, 'message': 'Question Bank not found.'}), 404

        for q_data in questions:
            prompt_text = str(q_data.get('prompt', '')).strip()
            opts = [o for o in q_data.get('options', []) if str(o.get('option_text', '')).strip()]
            if not prompt_text or len(opts) < 2 or not any(o.get('is_correct') for o in opts):
                continue

            q = Question(
                bank_id=bank.id,
                subject=q_data.get('subject') or bank.subject,
                chapter=q_data.get('chapter'),
                prompt=prompt_text,
                description=q_data.get('description'),
                question_type=q_data.get('question_type', 'single'),
                marks=float(q_data.get('marks', 1.0)),
                difficulty=q_data.get('difficulty', 'medium'),
                explanation=q_data.get('explanation', '')
            )
            db.session.add(q)
            db.session.flush()

            for opt_idx, opt_data in enumerate(opts):
                opt = QuestionOption(
                    question_id=q.id,
                    option_text=opt_data.get('option_text', '').strip(),
                    is_correct=bool(opt_data.get('is_correct', False)),
                    order_num=opt_idx + 1
                )
                db.session.add(opt)

            saved_count += 1

        db.session.commit()

    log_audit_event('ai_questions_saved', target_type, target_id, f'Saved {saved_count} AI questions into {target_type} {target_id}')

    return jsonify({
        'success': True,
        'message': f'Successfully saved {saved_count} questions into {target_type}.',
        'saved_count': saved_count
    })
