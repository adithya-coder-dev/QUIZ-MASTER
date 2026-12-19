import html
from app.models import db, User, Quiz, Question, QuestionBank, QuizAttempt, QuizResult, StudentAnswer
from app.services.demo_seeder import (
    seed_demo_data, DEMO_ADMIN_PASSWORD, DEMO_TEACHER_PASSWORD, DEMO_STUDENT_PASSWORD
)
from app.services.exam_engine import ExamEngine


def test_end_to_end_student_and_teacher_workflows(client, app):
    with app.app_context():
        stats = seed_demo_data()
        assert stats['admins_created'] == 1
        assert stats['teachers_created'] == 5
        assert stats['students_created'] == 30
        assert stats['question_banks_created'] >= 8
        assert stats['quizzes_created'] == 15
        assert stats['questions_created'] >= 150
        assert stats['attempts_created'] >= 100

        student = User.query.filter_by(username='demo_student_01').first()
        teacher1 = User.query.filter_by(username='demo_teacher_1').first()
        teacher2 = User.query.filter_by(username='demo_teacher_2').first()

        # Find an open published quiz owned by teacher1 not yet attempted by student
        attempted_qids = {r.quiz_id for r in QuizResult.query.filter_by(student_id=student.id).all()}
        target_quiz = Quiz.query.filter(
            Quiz.creator_id == teacher1.id,
            Quiz.is_published == True,
            Quiz.start_time == None,
            ~Quiz.id.in_(attempted_qids)
        ).first()
        assert target_quiz is not None
        target_quiz_id = target_quiz.id
        target_quiz_title = target_quiz.title
        before_teacher_results = QuizResult.query.filter_by(quiz_id=target_quiz_id).count()

    # 1. Student logs in, browses, completes quiz, checks history & dashboard
    client.post('/auth/login', data={'username_or_email': 'demo_student_01', 'password': DEMO_STUDENT_PASSWORD})
    browse_res = client.get('/student/quizzes')
    assert browse_res.status_code == 200
    assert html.escape(target_quiz_title).encode() in browse_res.data

    with app.app_context():
        attempt, err = ExamEngine.start_or_resume_attempt(target_quiz_id, student.id)
        assert err is None
        quiz_obj = db.session.get(Quiz, target_quiz_id)
        for q in quiz_obj.questions:
            corr_ids = [o.id for o in q.options if o.is_correct]
            ExamEngine.save_student_answer(attempt.id, student.id, q.id, corr_ids)
        result, _ = ExamEngine.submit_and_evaluate(attempt.id, student.id)
        result_id = result.id

    # Refreshing result page does not create duplicate submissions
    res_view1 = client.get(f'/student/result/{result_id}')
    res_view2 = client.get(f'/student/result/{result_id}')
    assert res_view1.status_code == 200
    assert res_view2.status_code == 200

    hist_res = client.get('/student/history')
    assert hist_res.status_code == 200
    assert b'Time Taken' in hist_res.data
    assert html.escape(target_quiz_title).encode() in hist_res.data

    dash_res = client.get('/student/dashboard')
    assert dash_res.status_code == 200
    assert b'Score Trend' in dash_res.data

    client.get('/auth/logout')

    # 2. Teacher1 logs in, verifies dashboard, quiz management, and updated submission count
    client.post('/auth/login', data={'username_or_email': 'demo_teacher_1', 'password': DEMO_TEACHER_PASSWORD})
    t_dash = client.get('/teacher/dashboard')
    assert t_dash.status_code == 200
    assert b'Subject-Wise Performance' in t_dash.data

    t_list = client.get('/teacher/quizzes')
    assert t_list.status_code == 200
    assert html.escape(target_quiz_title).encode() in t_list.data

    with app.app_context():
        after_teacher_results = QuizResult.query.filter_by(quiz_id=target_quiz_id).count()
        assert after_teacher_results == before_teacher_results + 1

    # 3. Question Bank functionality: view, add manual, edit (preserving historical attempts), reuse in new quiz
    with app.app_context():
        t1_bank = QuestionBank.query.filter_by(teacher_id=teacher1.id).first()
        assert t1_bank is not None
        assert len(t1_bank.questions) > 0
        bank_id = t1_bank.id
        attempted_q = Question.query.filter_by(bank_id=bank_id).first()
        attempted_q_id = attempted_q.id
        orig_prompt = attempted_q.prompt

    bank_list_res = client.get('/teacher/question-banks')
    assert bank_list_res.status_code == 200
    assert b'Manage Questions' in bank_list_res.data

    bank_detail_res = client.get(f'/teacher/question-bank/{bank_id}')
    assert bank_detail_res.status_code == 200

    # Edit bank question that has historical StudentAnswer records
    edit_res = client.post(f'/teacher/question-bank/{bank_id}/question/{attempted_q_id}/edit', data={
        'prompt': 'Updated Bank Question Prompt',
        'subject': 'Python Programming',
        'chapter': 'Variables & Control Flow',
        'marks': '2.0',
        'difficulty': 'medium',
        'explanation': 'Updated explanation',
        'option_text[]': ['Updated A', 'Updated B'],
        'is_correct[]': ['0']
    }, follow_redirects=True)
    assert edit_res.status_code == 200

    with app.app_context():
        # Historical question in the quiz still has its original prompt for past attempts
        hist_q = db.session.get(Question, attempted_q_id)
        assert hist_q.prompt == orig_prompt
        # Bank now holds the new updated question
        updated_bank_q = Question.query.filter_by(bank_id=bank_id, prompt='Updated Bank Question Prompt').first()
        assert updated_bank_q is not None
        updated_bank_q_id = updated_bank_q.id

    # Create a new quiz and import the bank question into it
    client.post('/teacher/quiz/new', data={
        'title': 'Reused Bank Quiz',
        'subject': 'Python Programming',
        'duration_minutes': '15',
        'pass_marks': '1.0'
    })
    with app.app_context():
        new_quiz = Quiz.query.filter_by(title='Reused Bank Quiz', creator_id=teacher1.id).first()
        assert new_quiz is not None
        new_quiz_id = new_quiz.id

    imp_res = client.post(f'/teacher/quiz/{new_quiz_id}/import-from-bank', data={
        'question_ids[]': [str(updated_bank_q_id)]
    }, follow_redirects=True)
    assert imp_res.status_code == 200
    with app.app_context():
        refreshed_new_quiz = db.session.get(Quiz, new_quiz_id)
        assert len(refreshed_new_quiz.questions) == 1
        assert refreshed_new_quiz.questions[0].prompt == 'Updated Bank Question Prompt'

    # 4. Cross-account isolation: teacher1 cannot view teacher2's quiz analytics or question bank
    with app.app_context():
        t2_quiz = Quiz.query.filter_by(creator_id=teacher2.id).first()
        t2_bank = QuestionBank.query.filter_by(teacher_id=teacher2.id).first()
        t2_quiz_id = t2_quiz.id
        t2_bank_id = t2_bank.id

    assert client.get(f'/teacher/quiz/{t2_quiz_id}/results').status_code == 404
    assert client.get(f'/teacher/question-bank/{t2_bank_id}').status_code == 404

    client.get('/auth/logout')

    # Student1 cannot view Student2's result
    with app.app_context():
        student2 = User.query.filter_by(username='demo_student_02').first()
        s2_result = QuizResult.query.filter_by(student_id=student2.id).first()
        s2_result_id = s2_result.id

    client.post('/auth/login', data={'username_or_email': 'demo_student_01', 'password': DEMO_STUDENT_PASSWORD})
    assert client.get(f'/student/result/{s2_result_id}').status_code == 403
    client.get('/auth/logout')

    # Demo Admin can view global platform overview
    client.post('/auth/login', data={'username_or_email': 'demo_admin', 'password': DEMO_ADMIN_PASSWORD})
    adm_res = client.get('/admin/dashboard')
    assert adm_res.status_code == 200
    assert b'Platform Command Center' in adm_res.data
