import csv
import io
from datetime import datetime
from flask import render_template, redirect, url_for, flash, request, jsonify, g, send_file, abort, Response, current_app
from app.teacher import teacher_bp
from app.models import db, Quiz, Question, QuestionOption, QuestionBank, QuizAttempt, StudentAnswer, QuizResult, User
from app.utils.auth_decorators import teacher_required, log_audit_event
from app.services.pdf_service import PDFService
from app.services.gemini_service import GeminiService

@teacher_bp.route('/dashboard')
@teacher_required
def dashboard():
    teacher_id = g.user.id

    # Real database statistics
    quizzes = Quiz.query.filter_by(creator_id=teacher_id).all()
    total_quizzes = len(quizzes)
    published_quizzes = sum(1 for q in quizzes if q.is_published)
    draft_quizzes = total_quizzes - published_quizzes

    quiz_ids = [q.id for q in quizzes]

    results = QuizResult.query.filter(QuizResult.quiz_id.in_(quiz_ids)).order_by(QuizResult.completed_at.desc()).all() if quiz_ids else []
    total_attempts = len(results)
    avg_score = round(sum(r.percentage for r in results) / total_attempts, 1) if total_attempts > 0 else 0.0

    # Recent submissions
    recent_submissions = results[:8]

    # Distinct participating students
    distinct_students = len({r.student_id for r in results})

    # Subject-wise statistics
    subject_map = {}
    for q in quizzes:
        entry = subject_map.setdefault(q.subject, {'subject': q.subject, 'quizzes': 0, 'attempts': 0, 'pct_sum': 0.0})
        entry['quizzes'] += 1
    for r in results:
        subj = r.quiz.subject
        entry = subject_map.setdefault(subj, {'subject': subj, 'quizzes': 0, 'attempts': 0, 'pct_sum': 0.0})
        entry['attempts'] += 1
        entry['pct_sum'] += r.percentage
    subject_stats = [
        {
            'subject': v['subject'],
            'quizzes': v['quizzes'],
            'attempts': v['attempts'],
            'avg_score': round(v['pct_sum'] / v['attempts'], 1) if v['attempts'] > 0 else 0.0
        }
        for v in subject_map.values()
    ]

    # Top-performing students across teacher's quizzes
    student_scores = {}
    for r in results:
        s_entry = student_scores.setdefault(r.student_id, {'student': r.student, 'attempts': 0, 'pct_sum': 0.0})
        s_entry['attempts'] += 1
        s_entry['pct_sum'] += r.percentage
    top_students = sorted(
        [
            {
                'name': v['student'].full_name,
                'username': v['student'].username,
                'attempts': v['attempts'],
                'avg_score': round(v['pct_sum'] / v['attempts'], 1)
            }
            for v in student_scores.values()
        ],
        key=lambda x: (-x['avg_score'], -x['attempts'])
    )[:5]

    ai_usage = GeminiService.get_usage_summary(user_id=teacher_id, limit=5)

    # Chart data: distribution of quiz results by grade range
    grade_distribution = {'<50%': 0, '50-69%': 0, '70-84%': 0, '85-100%': 0}
    for r in results:
        if r.percentage < 50:
            grade_distribution['<50%'] += 1
        elif r.percentage < 70:
            grade_distribution['50-69%'] += 1
        elif r.percentage < 85:
            grade_distribution['70-84%'] += 1
        else:
            grade_distribution['85-100%'] += 1

    # Per-quiz summaries for "Your Created Quizzes"
    quiz_results_map = {}
    for r in results:
        qr = quiz_results_map.setdefault(r.quiz_id, {'attempts': 0, 'pct_sum': 0.0})
        qr['attempts'] += 1
        qr['pct_sum'] += r.percentage

    quiz_summaries = []
    for q in quizzes[:6]:
        qr = quiz_results_map.get(q.id, {'attempts': 0, 'pct_sum': 0.0})
        q_avg = round(qr['pct_sum'] / qr['attempts'], 1) if qr['attempts'] > 0 else 0.0
        quiz_summaries.append({
            'quiz': q,
            'attempts': qr['attempts'],
            'avg_score': q_avg
        })

    return render_template(
        'teacher/dashboard.html',
        total_quizzes=total_quizzes,
        published_quizzes=published_quizzes,
        draft_quizzes=draft_quizzes,
        total_attempts=total_attempts,
        distinct_students=distinct_students,
        avg_score=avg_score,
        recent_submissions=recent_submissions,
        subject_stats=subject_stats,
        top_students=top_students,
        ai_usage=ai_usage,
        grade_distribution=grade_distribution,
        quizzes=quizzes[:5],
        quiz_summaries=quiz_summaries
    )


@teacher_bp.route('/quizzes')
@teacher_required
def list_quizzes():
    quizzes = Quiz.query.filter_by(creator_id=g.user.id).order_by(Quiz.created_at.desc()).all()
    return render_template('teacher/list_quizzes.html', quizzes=quizzes)


@teacher_bp.route('/quiz/new', methods=['GET', 'POST'])
@teacher_required
def create_quiz():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        subject = request.form.get('subject', '').strip()
        description = request.form.get('description', '').strip()
        difficulty = request.form.get('difficulty', 'medium')
        duration = int(request.form.get('duration_minutes', 30))
        pass_marks = float(request.form.get('pass_marks', 0.0))
        allow_explanations = bool(request.form.get('allow_explanations'))
        allow_result_view = bool(request.form.get('allow_result_view'))
        negative_marking = bool(request.form.get('negative_marking'))
        negative_mark_rate = float(request.form.get('negative_mark_rate', 0.25))

        start_time_raw = request.form.get('start_time')
        end_time_raw = request.form.get('end_time')

        start_time = datetime.fromisoformat(start_time_raw) if start_time_raw else None
        end_time = datetime.fromisoformat(end_time_raw) if end_time_raw else None

        if not title or not subject:
            flash('Title and Subject are required fields.', 'danger')
            return render_template('teacher/create_quiz.html')

        quiz = Quiz(
            title=title,
            subject=subject,
            description=description,
            difficulty=difficulty,
            creator_id=g.user.id,
            duration_minutes=duration,
            pass_marks=pass_marks,
            is_published=False,
            allow_explanations=allow_explanations,
            allow_result_view=allow_result_view,
            negative_marking=negative_marking,
            negative_mark_rate=negative_mark_rate,
            start_time=start_time,
            end_time=end_time
        )
        db.session.add(quiz)
        db.session.commit()

        log_audit_event('quiz_created', 'quiz', quiz.id, f'Created quiz: {quiz.title}')
        flash('Quiz created! Now add or generate questions for it.', 'success')
        return redirect(url_for('teacher.manage_questions', quiz_id=quiz.id))

    return render_template('teacher/create_quiz.html')


@teacher_bp.route('/quiz/<int:quiz_id>/edit', methods=['GET', 'POST'])
@teacher_required
def edit_quiz(quiz_id):
    quiz = Quiz.query.filter_by(id=quiz_id, creator_id=g.user.id).first_or_404()

    if request.method == 'POST':
        quiz.title = request.form.get('title', '').strip()
        quiz.subject = request.form.get('subject', '').strip()
        quiz.description = request.form.get('description', '').strip()
        quiz.difficulty = request.form.get('difficulty', 'medium')
        quiz.duration_minutes = int(request.form.get('duration_minutes', 30))
        quiz.pass_marks = float(request.form.get('pass_marks', 0.0))
        quiz.allow_explanations = bool(request.form.get('allow_explanations'))
        quiz.allow_result_view = bool(request.form.get('allow_result_view'))
        quiz.negative_marking = bool(request.form.get('negative_marking'))
        quiz.negative_mark_rate = float(request.form.get('negative_mark_rate', 0.25))

        start_time_raw = request.form.get('start_time')
        end_time_raw = request.form.get('end_time')
        quiz.start_time = datetime.fromisoformat(start_time_raw) if start_time_raw else None
        quiz.end_time = datetime.fromisoformat(end_time_raw) if end_time_raw else None

        db.session.commit()
        log_audit_event('quiz_updated', 'quiz', quiz.id, f'Updated quiz: {quiz.title}')
        flash('Quiz configuration updated.', 'success')
        return redirect(url_for('teacher.list_quizzes'))

    return render_template('teacher/edit_quiz.html', quiz=quiz)


@teacher_bp.route('/quiz/<int:quiz_id>/toggle-publish', methods=['POST'])
@teacher_required
def toggle_publish(quiz_id):
    quiz = Quiz.query.filter_by(id=quiz_id, creator_id=g.user.id).first_or_404()
    if not quiz.is_published and len(quiz.questions) == 0:
        flash('Cannot publish a quiz with 0 questions. Please add questions first.', 'warning')
        return redirect(url_for('teacher.manage_questions', quiz_id=quiz.id))

    quiz.is_published = not quiz.is_published
    quiz.calculate_total_marks()
    db.session.commit()

    status_str = "published" if quiz.is_published else "unpublished (saved as draft)"
    log_audit_event('quiz_published_toggle', 'quiz', quiz.id, f'Quiz {quiz.id} is now {status_str}')
    flash(f'Quiz "{quiz.title}" has been {status_str}.', 'success')
    return redirect(url_for('teacher.list_quizzes'))


@teacher_bp.route('/quiz/<int:quiz_id>/delete', methods=['POST'])
@teacher_required
def delete_quiz(quiz_id):
    quiz = Quiz.query.filter_by(id=quiz_id, creator_id=g.user.id).first_or_404()
    quiz_title = quiz.title
    db.session.delete(quiz)
    db.session.commit()

    log_audit_event('quiz_deleted', 'quiz', quiz_id, f'Deleted quiz: {quiz_title}')
    flash(f'Quiz "{quiz_title}" has been deleted.', 'info')
    return redirect(url_for('teacher.list_quizzes'))


@teacher_bp.route('/quiz/<int:quiz_id>/questions')
@teacher_required
def manage_questions(quiz_id):
    quiz = Quiz.query.filter_by(id=quiz_id, creator_id=g.user.id).first_or_404()
    question_banks = QuestionBank.query.filter_by(teacher_id=g.user.id).all()
    return render_template('teacher/manage_questions.html', quiz=quiz, question_banks=question_banks)


@teacher_bp.route('/quiz/<int:quiz_id>/questions/add', methods=['POST'])
@teacher_required
def add_question(quiz_id):
    quiz = Quiz.query.filter_by(id=quiz_id, creator_id=g.user.id).first_or_404()

    prompt = request.form.get('prompt', '').strip()
    q_type = request.form.get('question_type', 'single')
    marks = float(request.form.get('marks', 1.0))
    difficulty = request.form.get('difficulty', 'medium')
    explanation = request.form.get('explanation', '').strip()

    if not prompt:
        flash('Question prompt is required.', 'danger')
        return redirect(url_for('teacher.manage_questions', quiz_id=quiz.id))

    next_order = len(quiz.questions) + 1
    question = Question(
        quiz_id=quiz.id,
        prompt=prompt,
        question_type=q_type,
        marks=marks,
        difficulty=difficulty,
        explanation=explanation,
        order_num=next_order
    )
    db.session.add(question)
    db.session.flush()

    # Process options based on type
    if q_type == 'true_false':
        tf_answer = request.form.get('tf_answer', 'true') == 'true'
        opt1 = QuestionOption(question_id=question.id, option_text='True', is_correct=tf_answer, order_num=1)
        opt2 = QuestionOption(question_id=question.id, option_text='False', is_correct=(not tf_answer), order_num=2)
        db.session.add_all([opt1, opt2])
    else:
        # Multiple choice options
        option_texts = request.form.getlist('option_text[]')
        correct_indices = request.form.getlist('is_correct[]') # indices as strings
        correct_indices_set = set(correct_indices)

        for idx, text in enumerate(option_texts):
            clean_text = text.strip()
            if clean_text:
                is_corr = str(idx) in correct_indices_set
                opt = QuestionOption(
                    question_id=question.id,
                    option_text=clean_text,
                    is_correct=is_corr,
                    order_num=idx + 1
                )
                db.session.add(opt)

    quiz.calculate_total_marks()
    db.session.commit()

    flash('Question added successfully.', 'success')
    return redirect(url_for('teacher.manage_questions', quiz_id=quiz.id))


@teacher_bp.route('/question/<int:question_id>/delete', methods=['POST'])
@teacher_required
def delete_question(question_id):
    question = Question.query.get_or_404(question_id)
    quiz = question.quiz
    if quiz and quiz.creator_id != g.user.id:
        abort(403)

    db.session.delete(question)
    if quiz:
        quiz.calculate_total_marks()
    db.session.commit()

    flash('Question deleted.', 'info')
    return redirect(url_for('teacher.manage_questions', quiz_id=quiz.id))


@teacher_bp.route('/question/<int:question_id>/duplicate', methods=['POST'])
@teacher_required
def duplicate_question(question_id):
    question = Question.query.get_or_404(question_id)
    quiz = question.quiz
    if quiz and quiz.creator_id != g.user.id:
        abort(403)

    copy_q = Question(
        quiz_id=quiz.id,
        prompt=f"{question.prompt} (Copy)",
        description=question.description,
        question_type=question.question_type,
        marks=question.marks,
        negative_marks=question.negative_marks,
        difficulty=question.difficulty,
        explanation=question.explanation,
        order_num=len(quiz.questions) + 1
    )
    db.session.add(copy_q)
    db.session.flush()

    for opt in question.options:
        db.session.add(QuestionOption(
            question_id=copy_q.id,
            option_text=opt.option_text,
            is_correct=opt.is_correct,
            order_num=opt.order_num
        ))

    quiz.calculate_total_marks()
    db.session.commit()
    flash('Question duplicated.', 'success')
    return redirect(url_for('teacher.manage_questions', quiz_id=quiz.id))


@teacher_bp.route('/quiz/<int:quiz_id>/results')
@teacher_required
def quiz_results(quiz_id):
    quiz = Quiz.query.filter_by(id=quiz_id, creator_id=g.user.id).first_or_404()
    results = QuizResult.query.filter_by(quiz_id=quiz.id).order_by(QuizResult.completed_at.desc()).all()

    # Question-wise error analysis
    question_stats = []
    total_submissions = len(results)

    for q in quiz.questions:
        answers = StudentAnswer.query.filter_by(question_id=q.id).all()
        correct_count = sum(1 for a in answers if a.is_correct)
        incorrect_count = sum(1 for a in answers if a.is_correct is False)
        pass_rate = round((correct_count / len(answers) * 100.0), 1) if answers else 0.0

        question_stats.append({
            'question': q,
            'total_answers': len(answers),
            'correct_count': correct_count,
            'incorrect_count': incorrect_count,
            'pass_rate': pass_rate,
            'is_difficult': pass_rate < 50.0 and len(answers) >= 3
        })

    return render_template(
        'teacher/quiz_results.html',
        quiz=quiz,
        results=results,
        question_stats=question_stats,
        total_submissions=total_submissions
    )


@teacher_bp.route('/quiz/<int:quiz_id>/export-csv')
@teacher_required
def export_results_csv(quiz_id):
    quiz = Quiz.query.filter_by(id=quiz_id, creator_id=g.user.id).first_or_404()
    results = QuizResult.query.filter_by(quiz_id=quiz.id).order_by(QuizResult.completed_at.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'Student Name',
        'Student Email',
        'Score Obtained',
        'Maximum Score',
        'Percentage',
        'Status',
        'Total Questions',
        'Answered',
        'Correct',
        'Incorrect',
        'Completion Date UTC'
    ])

    for r in results:
        writer.writerow([
            r.student.full_name,
            r.student.email,
            r.score_obtained,
            r.maximum_score,
            f"{r.percentage:.2f}%",
            'PASSED' if r.is_passed else 'FAILED',
            r.total_questions,
            r.answered_questions,
            r.correct_answers,
            r.incorrect_answers,
            r.completed_at.strftime('%Y-%m-%d %H:%M:%S')
        ])

    output.seek(0)
    filename = f"Results_Quiz_{quiz.id}_{datetime.utcnow().strftime('%Y%m%d')}.csv"
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@teacher_bp.route('/question-banks', methods=['GET', 'POST'])
@teacher_required
def question_banks():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        subject = request.form.get('subject', '').strip()
        description = request.form.get('description', '').strip()

        if not name or not subject:
            flash('Bank name and subject are required.', 'danger')
            return redirect(url_for('teacher.question_banks'))

        qb = QuestionBank(
            name=name,
            subject=subject,
            description=description,
            teacher_id=g.user.id
        )
        db.session.add(qb)
        db.session.commit()
        flash(f'Question Bank "{name}" created.', 'success')
        return redirect(url_for('teacher.question_banks'))

    subject_filter = request.args.get('subject', '').strip()
    query = QuestionBank.query.filter_by(teacher_id=g.user.id)
    if subject_filter:
        query = query.filter_by(subject=subject_filter)
    banks = query.order_by(QuestionBank.created_at.desc()).all()
    all_subjects = sorted({b.subject for b in QuestionBank.query.filter_by(teacher_id=g.user.id).all()})
    return render_template('teacher/question_banks.html', banks=banks, all_subjects=all_subjects, current_subject=subject_filter)


@teacher_bp.route('/question-bank/<int:bank_id>')
@teacher_required
def question_bank_detail(bank_id):
    bank = QuestionBank.query.filter_by(id=bank_id, teacher_id=g.user.id).first_or_404()
    subject_filter = request.args.get('subject', '').strip()
    chapter_filter = request.args.get('chapter', '').strip()
    search = request.args.get('q', '').strip()

    q_query = Question.query.filter_by(bank_id=bank.id)
    if subject_filter:
        q_query = q_query.filter_by(subject=subject_filter)
    if chapter_filter:
        q_query = q_query.filter_by(chapter=chapter_filter)
    if search:
        q_query = q_query.filter(Question.prompt.ilike(f'%{search}%'))

    questions = q_query.order_by(Question.created_at.desc()).all()

    all_bank_questions = Question.query.filter_by(bank_id=bank.id).all()
    subjects = sorted({q.subject for q in all_bank_questions if q.subject} | {bank.subject})
    chapters = sorted({q.chapter for q in all_bank_questions if q.chapter})

    teacher_quizzes = Quiz.query.filter_by(creator_id=g.user.id).order_by(Quiz.created_at.desc()).all()

    return render_template(
        'teacher/question_bank_detail.html',
        bank=bank,
        questions=questions,
        subjects=subjects,
        chapters=chapters,
        teacher_quizzes=teacher_quizzes,
        current_subject=subject_filter,
        current_chapter=chapter_filter,
        current_search=search
    )


@teacher_bp.route('/question-bank/<int:bank_id>/add-question', methods=['POST'])
@teacher_required
def add_question_to_bank(bank_id):
    bank = QuestionBank.query.filter_by(id=bank_id, teacher_id=g.user.id).first_or_404()
    prompt = request.form.get('prompt', '').strip()
    q_type = request.form.get('question_type', 'single')
    subject = request.form.get('subject', '').strip() or bank.subject
    chapter = request.form.get('chapter', '').strip() or None
    marks = float(request.form.get('marks', 1.0))
    difficulty = request.form.get('difficulty', 'medium')
    explanation = request.form.get('explanation', '').strip()

    if not prompt:
        flash('Question prompt is required.', 'danger')
        return redirect(url_for('teacher.question_bank_detail', bank_id=bank.id))

    # Prevent duplicate prompt in same bank
    norm_new = ' '.join(prompt.lower().split())
    existing_prompts = {' '.join(q.prompt.lower().split()) for q in bank.questions}
    if norm_new in existing_prompts:
        flash('This question already exists in the Question Bank.', 'warning')
        return redirect(url_for('teacher.question_bank_detail', bank_id=bank.id))

    question = Question(
        bank_id=bank.id,
        subject=subject,
        chapter=chapter,
        prompt=prompt,
        question_type=q_type if q_type in {'single', 'multiple', 'true_false'} else 'single',
        marks=marks,
        difficulty=difficulty,
        explanation=explanation
    )
    db.session.add(question)
    db.session.flush()

    if question.question_type == 'true_false':
        tf_answer = request.form.get('tf_answer', 'true') == 'true'
        db.session.add(QuestionOption(question_id=question.id, option_text='True', is_correct=tf_answer, order_num=1))
        db.session.add(QuestionOption(question_id=question.id, option_text='False', is_correct=(not tf_answer), order_num=2))
    else:
        option_texts = request.form.getlist('option_text[]')
        correct_indices = set(request.form.getlist('is_correct[]'))
        for idx, text in enumerate(option_texts):
            clean = text.strip()
            if clean:
                db.session.add(QuestionOption(
                    question_id=question.id,
                    option_text=clean,
                    is_correct=(str(idx) in correct_indices),
                    order_num=idx + 1
                ))

    db.session.commit()
    flash('Question added to Question Bank.', 'success')
    return redirect(url_for('teacher.question_bank_detail', bank_id=bank.id))


@teacher_bp.route('/question-bank/<int:bank_id>/import-from-quiz', methods=['POST'])
@teacher_required
def import_quiz_questions_to_bank(bank_id):
    bank = QuestionBank.query.filter_by(id=bank_id, teacher_id=g.user.id).first_or_404()
    source_quiz_id = request.form.get('source_quiz_id', type=int)
    source_quiz = Quiz.query.filter_by(id=source_quiz_id, creator_id=g.user.id).first()
    if not source_quiz:
        flash('Source quiz not found or unauthorized.', 'danger')
        return redirect(url_for('teacher.question_bank_detail', bank_id=bank.id))

    existing_prompts = {' '.join(q.prompt.lower().split()) for q in bank.questions}
    imported = 0
    skipped = 0

    for q in source_quiz.questions:
        norm = ' '.join(q.prompt.lower().split())
        if norm in existing_prompts:
            skipped += 1
            continue

        if q.bank_id is None:
            # Link existing question directly without duplicating text/options
            q.bank_id = bank.id
            if not q.subject:
                q.subject = source_quiz.subject
            if not q.chapter:
                q.chapter = source_quiz.chapter
        elif q.bank_id != bank.id:
            # Already in another bank: create clean reusable bank entry
            new_q = Question(
                bank_id=bank.id,
                subject=q.subject or source_quiz.subject,
                chapter=q.chapter or source_quiz.chapter,
                prompt=q.prompt,
                description=q.description,
                question_type=q.question_type,
                marks=q.marks,
                difficulty=q.difficulty,
                explanation=q.explanation
            )
            db.session.add(new_q)
            db.session.flush()
            for opt in q.options:
                db.session.add(QuestionOption(
                    question_id=new_q.id,
                    option_text=opt.option_text,
                    is_correct=opt.is_correct,
                    order_num=opt.order_num
                ))
        existing_prompts.add(norm)
        imported += 1

    db.session.commit()
    flash(f'Imported {imported} question(s) into "{bank.name}" ({skipped} duplicate(s) skipped).', 'success')
    return redirect(url_for('teacher.question_bank_detail', bank_id=bank.id))


@teacher_bp.route('/question-bank/<int:bank_id>/question/<int:question_id>/edit', methods=['POST'])
@teacher_required
def edit_bank_question(bank_id, question_id):
    bank = QuestionBank.query.filter_by(id=bank_id, teacher_id=g.user.id).first_or_404()
    question = Question.query.filter_by(id=question_id, bank_id=bank.id).first_or_404()

    new_prompt = request.form.get('prompt', '').strip()
    new_subject = request.form.get('subject', '').strip() or question.subject or bank.subject
    new_chapter = request.form.get('chapter', '').strip() or None
    new_explanation = request.form.get('explanation', '').strip()
    new_marks = float(request.form.get('marks', question.marks or 1.0))
    new_difficulty = request.form.get('difficulty', question.difficulty or 'medium')

    if not new_prompt:
        flash('Question prompt cannot be empty.', 'danger')
        return redirect(url_for('teacher.question_bank_detail', bank_id=bank.id))

    option_texts = request.form.getlist('option_text[]')
    correct_indices = set(request.form.getlist('is_correct[]'))

    # Protect historical student attempt records: if any StudentAnswer references this question,
    # unlink the attempted question from the bank and create a new updated version in the bank.
    if question.student_answers.count() > 0:
        question.bank_id = None
        target_q = Question(
            bank_id=bank.id,
            subject=new_subject,
            chapter=new_chapter,
            prompt=new_prompt,
            question_type=question.question_type,
            marks=new_marks,
            difficulty=new_difficulty,
            explanation=new_explanation
        )
        db.session.add(target_q)
        db.session.flush()
    else:
        target_q = question
        target_q.prompt = new_prompt
        target_q.subject = new_subject
        target_q.chapter = new_chapter
        target_q.marks = new_marks
        target_q.difficulty = new_difficulty
        target_q.explanation = new_explanation
        QuestionOption.query.filter_by(question_id=target_q.id).delete()

    for idx, text in enumerate(option_texts):
        clean = text.strip()
        if clean:
            db.session.add(QuestionOption(
                question_id=target_q.id,
                option_text=clean,
                is_correct=(str(idx) in correct_indices),
                order_num=idx + 1
            ))

    db.session.commit()
    flash('Question updated successfully without altering historical student attempts.', 'success')
    return redirect(url_for('teacher.question_bank_detail', bank_id=bank.id))


@teacher_bp.route('/question-bank/<int:bank_id>/question/<int:question_id>/delete', methods=['POST'])
@teacher_required
def delete_bank_question(bank_id, question_id):
    bank = QuestionBank.query.filter_by(id=bank_id, teacher_id=g.user.id).first_or_404()
    question = Question.query.filter_by(id=question_id, bank_id=bank.id).first_or_404()

    if question.quiz_id is not None:
        # Question is still part of a quiz; unlink from bank safely
        question.bank_id = None
    else:
        db.session.delete(question)

    db.session.commit()
    flash('Question removed from Question Bank.', 'info')
    return redirect(url_for('teacher.question_bank_detail', bank_id=bank.id))


@teacher_bp.route('/quiz/<int:quiz_id>/import-from-bank', methods=['POST'])
@teacher_required
def import_bank_questions_to_quiz(quiz_id):
    quiz = Quiz.query.filter_by(id=quiz_id, creator_id=g.user.id).first_or_404()
    selected_ids = request.form.getlist('question_ids[]')
    if not selected_ids:
        flash('Please select at least one question from the Question Bank.', 'warning')
        return redirect(url_for('teacher.manage_questions', quiz_id=quiz.id))

    existing_prompts = {' '.join(q.prompt.lower().split()) for q in quiz.questions}
    current_order = len(quiz.questions)
    added = 0
    skipped = 0

    for qid_str in selected_ids:
        try:
            qid = int(qid_str)
        except ValueError:
            continue
        bank_q = db.session.get(Question, qid)
        if not bank_q or not bank_q.bank or bank_q.bank.teacher_id != g.user.id:
            continue

        norm = ' '.join(bank_q.prompt.lower().split())
        if norm in existing_prompts:
            skipped += 1
            continue

        current_order += 1
        if bank_q.quiz_id is None:
            # Link directly when not already attached to another quiz
            bank_q.quiz_id = quiz.id
            bank_q.order_num = current_order
        else:
            # Reuse into this quiz cleanly without detaching from the original quiz
            new_q = Question(
                quiz_id=quiz.id,
                subject=bank_q.subject or quiz.subject,
                chapter=bank_q.chapter or quiz.chapter,
                prompt=bank_q.prompt,
                description=bank_q.description,
                question_type=bank_q.question_type,
                marks=bank_q.marks,
                difficulty=bank_q.difficulty,
                explanation=bank_q.explanation,
                order_num=current_order
            )
            db.session.add(new_q)
            db.session.flush()
            for opt in bank_q.options:
                db.session.add(QuestionOption(
                    question_id=new_q.id,
                    option_text=opt.option_text,
                    is_correct=opt.is_correct,
                    order_num=opt.order_num
                ))
        existing_prompts.add(norm)
        added += 1

    quiz.calculate_total_marks()
    db.session.commit()
    flash(f'Added {added} question(s) from Question Bank to "{quiz.title}" ({skipped} duplicate(s) skipped).', 'success')
    return redirect(url_for('teacher.manage_questions', quiz_id=quiz.id))


@teacher_bp.route('/quiz/ai-generate', methods=['GET'])
@teacher_required
def ai_generate_quiz():
    is_configured = GeminiService.is_configured()
    teacher_quizzes = Quiz.query.filter_by(creator_id=g.user.id).order_by(Quiz.created_at.desc()).all()

    # Collect distinct subjects and chapters from existing quizzes & banks for easy selection
    quiz_subjects = {r[0] for r in db.session.query(Quiz.subject).distinct().all() if r[0]}
    bank_subjects = {r[0] for r in db.session.query(QuestionBank.subject).distinct().all() if r[0]}
    subjects = sorted(quiz_subjects | bank_subjects)

    quiz_chapters = {r[0] for r in db.session.query(Quiz.chapter).distinct().all() if r[0]}
    question_chapters = {r[0] for r in db.session.query(Question.chapter).distinct().all() if r[0]}
    chapters = sorted(quiz_chapters | question_chapters)

    selected_quiz_id = request.args.get('quiz_id', type=int)

    return render_template(
        'teacher/ai_generate_quiz.html',
        is_configured=is_configured,
        model_name=current_app.config.get('GEMINI_MODEL', 'gemini-3.5-flash-lite'),
        quizzes=teacher_quizzes,
        subjects=subjects,
        chapters=chapters,
        selected_quiz_id=selected_quiz_id
    )


@teacher_bp.route('/quiz/ai-save', methods=['POST'])
@teacher_required
def ai_save_quiz():
    data = request.get_json() or {}
    mode = data.get('mode', 'new_quiz')  # 'new_quiz' or 'existing_quiz'
    questions_payload = data.get('questions', [])

    if not isinstance(questions_payload, list) or len(questions_payload) == 0:
        return jsonify({'success': False, 'message': 'At least one valid question is required before saving.'}), 400

    # Validate every question strictly on the backend
    validated_items = []
    for idx, q_data in enumerate(questions_payload, start=1):
        prompt_text = str(q_data.get('prompt', '')).strip()
        if not prompt_text:
            return jsonify({'success': False, 'message': f'Question {idx} is missing question text.'}), 400

        q_type = q_data.get('question_type', 'single')
        if q_type not in {'single', 'multiple', 'true_false'}:
            q_type = 'single'

        raw_opts = q_data.get('options', [])
        clean_opts = [
            {
                'option_text': str(o.get('option_text', '')).strip(),
                'is_correct': bool(o.get('is_correct', False))
            }
            for o in raw_opts
            if isinstance(o, dict) and str(o.get('option_text', '')).strip()
        ]
        if len(clean_opts) < 2:
            return jsonify({'success': False, 'message': f'Question {idx} must have at least 2 non-empty answer options.'}), 400

        correct_count = sum(1 for o in clean_opts if o['is_correct'])
        if correct_count == 0:
            return jsonify({'success': False, 'message': f'Question {idx} must have at least one correct answer selected.'}), 400
        if q_type in {'single', 'true_false'} and correct_count != 1:
            return jsonify({'success': False, 'message': f'Question {idx} ({q_type}) must have exactly one correct answer.'}), 400

        try:
            marks = float(q_data.get('marks', 1.0))
            if marks <= 0:
                marks = 1.0
        except (TypeError, ValueError):
            marks = 1.0

        validated_items.append({
            'prompt': prompt_text,
            'description': str(q_data.get('description') or '').strip() or None,
            'question_type': q_type,
            'marks': marks,
            'difficulty': q_data.get('difficulty', 'medium') if q_data.get('difficulty') in {'easy', 'medium', 'hard'} else 'medium',
            'explanation': str(q_data.get('explanation') or '').strip(),
            'options': clean_opts
        })

    subject = str(data.get('subject', '')).strip()
    chapter = str(data.get('chapter', '')).strip() or None

    try:
        if mode == 'existing_quiz':
            target_quiz_id = data.get('target_quiz_id')
            quiz = Quiz.query.filter_by(id=target_quiz_id, creator_id=g.user.id).first()
            if not quiz:
                return jsonify({'success': False, 'message': 'Target quiz not found or unauthorized.'}), 404
            if not subject:
                subject = quiz.subject
            if not chapter:
                chapter = quiz.chapter
        else:
            title = str(data.get('title', '')).strip()
            if not title or not subject:
                return jsonify({'success': False, 'message': 'Quiz Title and Subject are required to create a new quiz.'}), 400

            try:
                duration_minutes = max(1, min(360, int(data.get('duration_minutes', 30))))
            except (TypeError, ValueError):
                duration_minutes = 30

            try:
                pass_marks = max(0.0, float(data.get('pass_marks', 0.0)))
            except (TypeError, ValueError):
                pass_marks = 0.0

            difficulty = data.get('difficulty', 'medium')
            if difficulty not in {'easy', 'medium', 'hard'}:
                difficulty = 'medium'

            quiz = Quiz(
                title=title,
                subject=subject,
                chapter=chapter,
                description=str(data.get('description', '')).strip() or f'AI-generated assessment on {subject}' + (f' ({chapter})' if chapter else ''),
                difficulty=difficulty,
                creator_id=g.user.id,
                duration_minutes=duration_minutes,
                pass_marks=pass_marks,
                is_published=bool(data.get('publish_now', False)),
                allow_explanations=True,
                allow_result_view=True
            )
            db.session.add(quiz)
            db.session.flush()

        current_order = len(quiz.questions)
        for item in validated_items:
            current_order += 1
            q = Question(
                quiz_id=quiz.id,
                subject=subject,
                chapter=chapter,
                prompt=item['prompt'],
                description=item['description'],
                question_type=item['question_type'],
                marks=item['marks'],
                difficulty=item['difficulty'],
                explanation=item['explanation'],
                order_num=current_order
            )
            db.session.add(q)
            db.session.flush()

            for opt_idx, opt_data in enumerate(item['options'], start=1):
                db.session.add(QuestionOption(
                    question_id=q.id,
                    option_text=opt_data['option_text'],
                    is_correct=opt_data['is_correct'],
                    order_num=opt_idx
                ))

        quiz.calculate_total_marks()
        db.session.commit()

        log_audit_event(
            'ai_quiz_saved',
            'quiz',
            quiz.id,
            f'Saved {len(validated_items)} AI-generated questions to quiz "{quiz.title}" ({subject})'
        )

        return jsonify({
            'success': True,
            'message': f'Saved "{quiz.title}" with {len(validated_items)} questions.',
            'quiz_id': quiz.id,
            'redirect_url': url_for('teacher.manage_questions', quiz_id=quiz.id)
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': f'Database error saving quiz: {str(e)}'}), 500
