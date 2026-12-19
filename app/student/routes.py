from datetime import datetime
from flask import render_template, redirect, url_for, flash, request, jsonify, g, send_file, abort
from app.student import student_bp
from app.models import db, Quiz, Question, QuizAttempt, StudentAnswer, QuizResult, Notification
from app.utils.auth_decorators import student_required, log_audit_event
from app.services.exam_engine import ExamEngine
from app.services.pdf_service import PDFService

@student_bp.route('/dashboard')
@student_required
def dashboard():
    student_id = g.user.id
    now = datetime.utcnow()

    # Real database statistics
    attempts = QuizAttempt.query.filter_by(student_id=student_id).all()
    completed_results = QuizResult.query.filter_by(student_id=student_id).order_by(QuizResult.completed_at.desc()).all()

    total_attempted = len(completed_results)
    passed_count = sum(1 for r in completed_results if r.is_passed)
    avg_score_pct = round(sum(r.percentage for r in completed_results) / total_attempted, 1) if total_attempted > 0 else 0.0

    # Active / In-progress attempt
    active_attempt = QuizAttempt.query.filter_by(
        student_id=student_id,
        is_completed=False
    ).first()

    # Completed quiz IDs to differentiate
    completed_quiz_ids = {r.quiz_id for r in completed_results}

    # Available quizzes currently open
    pending_query = Quiz.query.filter(
        Quiz.is_published == True,
        (Quiz.start_time == None) | (Quiz.start_time <= now),
        ~Quiz.id.in_(completed_quiz_ids) if completed_quiz_ids else True
    )
    pending_count = pending_query.count()
    available_quizzes = pending_query.order_by(Quiz.created_at.desc()).limit(6).all()

    # Upcoming examinations
    upcoming_quizzes = Quiz.query.filter(
        Quiz.is_published == True,
        Quiz.start_time > now
    ).order_by(Quiz.start_time.asc()).limit(4).all()

    # Subject-wise progress
    subj_map = {}
    for r in completed_results:
        s = r.quiz.subject
        entry = subj_map.setdefault(s, {'subject': s, 'attempts': 0, 'pct_sum': 0.0})
        entry['attempts'] += 1
        entry['pct_sum'] += r.percentage
    subject_progress = [
        {
            'subject': v['subject'],
            'attempts': v['attempts'],
            'avg_score': round(v['pct_sum'] / v['attempts'], 1)
        }
        for v in subj_map.values()
    ]

    # Chronological performance chart data
    chron_results = list(reversed(completed_results[:10]))
    perf_labels = [r.quiz.title[:22] for r in chron_results]
    perf_scores = [r.percentage for r in chron_results]

    return render_template(
        'student/dashboard.html',
        total_attempted=total_attempted,
        passed_count=passed_count,
        avg_score_pct=avg_score_pct,
        pending_count=pending_count,
        active_attempt=active_attempt,
        recent_results=completed_results[:5],
        available_quizzes=available_quizzes,
        upcoming_quizzes=upcoming_quizzes,
        subject_progress=subject_progress,
        perf_labels=perf_labels,
        perf_scores=perf_scores
    )


@student_bp.route('/quizzes')
@student_required
def browse_quizzes():
    query = Quiz.query.filter_by(is_published=True)

    # Search filter
    search_term = request.args.get('q', '').strip()
    if search_term:
        query = query.filter(Quiz.title.ilike(f'%{search_term}%') | Quiz.description.ilike(f'%{search_term}%'))

    # Subject filter
    subject = request.args.get('subject', '').strip()
    if subject:
        query = query.filter_by(subject=subject)

    # Difficulty filter
    difficulty = request.args.get('difficulty', '').strip()
    if difficulty:
        query = query.filter_by(difficulty=difficulty)

    quizzes = query.order_by(Quiz.created_at.desc()).all()

    # Distinct subjects for filter dropdown
    all_subjects = [r[0] for r in db.session.query(Quiz.subject).distinct().filter_by(is_published=True).all()]

    # Student completed map
    completed_map = {r.quiz_id: r for r in QuizResult.query.filter_by(student_id=g.user.id).all()}

    return render_template(
        'student/browse_quizzes.html',
        quizzes=quizzes,
        all_subjects=all_subjects,
        completed_map=completed_map,
        current_search=search_term,
        current_subject=subject,
        current_difficulty=difficulty
    )


@student_bp.route('/quiz/<int:quiz_id>')
@student_required
def quiz_details(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    if not quiz.is_published:
        flash('This quiz is not currently available.', 'warning')
        return redirect(url_for('student.browse_quizzes'))

    # Check if already attempted
    previous_result = QuizResult.query.filter_by(
        quiz_id=quiz.id,
        student_id=g.user.id
    ).first()

    # Check if active attempt in progress
    active_attempt = QuizAttempt.query.filter_by(
        quiz_id=quiz.id,
        student_id=g.user.id,
        is_completed=False
    ).first()

    return render_template(
        'student/quiz_details.html',
        quiz=quiz,
        previous_result=previous_result,
        active_attempt=active_attempt
    )


@student_bp.route('/quiz/<int:quiz_id>/attempt', methods=['GET', 'POST'])
@student_required
def take_quiz(quiz_id):
    attempt, err = ExamEngine.start_or_resume_attempt(quiz_id, g.user.id)
    if err:
        flash(err, 'danger')
        return redirect(url_for('student.quiz_details', quiz_id=quiz_id))

    quiz = attempt.quiz
    questions = quiz.questions

    # Preload saved answers
    answers = {a.question_id: a for a in attempt.student_answers.all()}

    # Format questions data with existing selections for client-side restoration
    questions_payload = []
    for q in questions:
        ans_record = answers.get(q.id)
        selected_ids = ans_record.get_selected_option_ids() if ans_record else []
        is_review = ans_record.is_marked_for_review if ans_record else False

        questions_payload.append({
            'id': q.id,
            'order_num': q.order_num,
            'prompt': q.prompt,
            'description': q.description,
            'question_type': q.question_type,
            'marks': q.marks,
            'selected_options': selected_ids,
            'is_marked_for_review': is_review,
            'options': [
                {'id': opt.id, 'text': opt.option_text}
                for opt in q.options
            ]
        })

    remaining_sec = attempt.remaining_seconds()

    return render_template(
        'student/take_quiz.html',
        quiz=quiz,
        attempt=attempt,
        questions_payload=questions_payload,
        remaining_seconds=remaining_sec
    )


@student_bp.route('/attempt/<int:attempt_id>/autosave', methods=['POST'])
@student_required
def autosave_answer(attempt_id):
    data = request.get_json() or {}
    question_id = data.get('question_id')
    selected_option_ids = data.get('selected_option_ids', [])
    is_review = data.get('is_marked_for_review', False)

    if not question_id:
        return jsonify({'success': False, 'message': 'Missing question_id'}), 400

    success, msg = ExamEngine.save_student_answer(
        attempt_id=attempt_id,
        student_id=g.user.id,
        question_id=int(question_id),
        selected_option_ids=selected_option_ids,
        is_review=is_review
    )

    attempt = QuizAttempt.query.get(attempt_id)
    remaining = attempt.remaining_seconds() if attempt else 0

    return jsonify({
        'success': success,
        'message': msg,
        'remaining_seconds': remaining
    })


@student_bp.route('/attempt/<int:attempt_id>/submit', methods=['POST'])
@student_required
def submit_quiz(attempt_id):
    result, msg = ExamEngine.submit_and_evaluate(attempt_id, g.user.id)
    if not result:
        flash(msg, 'danger')
        return redirect(url_for('student.dashboard'))

    log_audit_event('quiz_submitted', 'quiz_attempt', attempt_id, f'Submitted score: {result.score_obtained}/{result.maximum_score}')
    flash('Examination submitted successfully! Here are your results.', 'success')
    return redirect(url_for('student.view_result', result_id=result.id))


@student_bp.route('/result/<int:result_id>')
@student_required
def view_result(result_id):
    result = QuizResult.query.get_or_404(result_id)
    if result.student_id != g.user.id:
        abort(403)

    quiz = result.quiz
    attempt = result.attempt
    answers = {a.question_id: a for a in attempt.student_answers.all()}

    # Detailed questions breakdown if permitted
    questions_analysis = []
    if quiz.allow_result_view:
        for q in quiz.questions:
            ans = answers.get(q.id)
            selected_ids = set(ans.get_selected_option_ids()) if ans else set()
            correct_ids = {opt.id for opt in q.options if opt.is_correct}

            questions_analysis.append({
                'question': q,
                'user_selected_ids': selected_ids,
                'correct_ids': correct_ids,
                'is_correct': ans.is_correct if ans else False,
                'marks_obtained': ans.marks_obtained if ans else 0.0,
                'explanation': q.explanation if quiz.allow_explanations else None
            })

    return render_template(
        'student/result.html',
        result=result,
        quiz=quiz,
        questions_analysis=questions_analysis
    )


@student_bp.route('/result/<int:result_id>/pdf')
@student_required
def download_result_pdf(result_id):
    result = QuizResult.query.get_or_404(result_id)
    if result.student_id != g.user.id and not g.user.has_role('teacher') and not g.user.has_role('admin'):
        abort(403)

    pdf_buffer = PDFService.generate_result_report(result)
    filename = f"Scorecard_Quiz_{result.quiz_id}_Attempt_{result.attempt_id}.pdf"

    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=filename
    )


@student_bp.route('/history')
@student_required
def history():
    results = QuizResult.query.filter_by(student_id=g.user.id).order_by(QuizResult.completed_at.desc()).all()
    time_taken_map = {}
    for r in results:
        if r.attempt and r.attempt.start_time:
            end_dt = r.attempt.end_time or r.completed_at
            secs = max(0, int((end_dt - r.attempt.start_time).total_seconds()))
            mins, rem_secs = divmod(secs, 60)
            time_taken_map[r.id] = f"{mins}m {rem_secs}s"
        else:
            time_taken_map[r.id] = "-"
    return render_template('student/history.html', results=results, time_taken_map=time_taken_map)
