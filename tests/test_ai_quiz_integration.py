from app.models import db, Quiz, Question
from app.services.gemini_service import GeminiService
from app.services.exam_engine import ExamEngine


def test_ai_generate_quiz_page_access_and_no_key_leak(client, app, teacher_user, student_user):
    # Set a sentinel key in config to verify it is never leaked to HTML
    app.config['GEMINI_API_KEY'] = 'AIzaSyTestSentinelSecretKey999'

    # Student forbidden
    with client.session_transaction() as sess:
        sess['user_id'] = student_user.id
    res_student = client.get('/teacher/quiz/ai-generate')
    assert res_student.status_code == 403

    # Teacher allowed
    with client.session_transaction() as sess:
        sess['user_id'] = teacher_user.id
    res_teacher = client.get('/teacher/quiz/ai-generate')
    assert res_teacher.status_code == 200
    assert b'Generate AI Quiz' in res_teacher.data
    assert b'Gemini API Connected' not in res_teacher.data
    assert b'Gemini AI Studio' not in res_teacher.data
    assert b'Back to Quizzes' not in res_teacher.data
    assert b'AIzaSyTestSentinelSecretKey999' not in res_teacher.data

    # Quiz Management list page has AI Generate Quiz button
    list_res = client.get('/teacher/quizzes')
    assert list_res.status_code == 200
    assert b'AI Generate Quiz' in list_res.data


def test_gemini_validation_supports_all_question_types():
    raw_items = [
        {
            'prompt': 'Which are prime numbers?',
            'question_type': 'multiple',
            'difficulty': 'medium',
            'marks': 2.0,
            'explanation': '2 and 3 are prime.',
            'options': [
                {'option_text': '2', 'is_correct': True},
                {'option_text': '3', 'is_correct': True},
                {'option_text': '4', 'is_correct': False},
            ]
        },
        {
            'prompt': 'Water freezes at 0 C.',
            'question_type': 'true_false',
            'difficulty': 'easy',
            'marks': 1.0,
            'options': [
                {'option_text': 'True', 'is_correct': True},
                {'option_text': 'False', 'is_correct': False},
            ]
        }
    ]
    validated = GeminiService._validate_questions(raw_items, 'medium', ['multiple', 'true_false'])
    assert len(validated) == 2
    assert validated[0]['question_type'] == 'multiple'
    assert sum(1 for o in validated[0]['options'] if o['is_correct']) == 2
    assert validated[1]['question_type'] == 'true_false'
    assert len(validated[1]['options']) == 2


def test_gemini_rate_limit_and_invalid_key_error_formatting():
    rate_err = GeminiService._format_api_error(Exception('429 RESOURCE_EXHAUSTED: Quota exceeded'))
    assert rate_err['success'] is False
    assert rate_err['error'] == 'RATE_LIMIT_EXCEEDED'

    key_err = GeminiService._format_api_error(Exception('400 API_KEY_INVALID: API key not valid'))
    assert key_err['success'] is False
    assert key_err['error'] == 'INVALID_API_KEY'


def test_ai_save_quiz_validation_and_student_attempt_flow(client, app, teacher_user, student_user):
    with client.session_transaction() as sess:
        sess['user_id'] = teacher_user.id

    # 1. Invalid payload: no correct answer
    bad_res = client.post('/teacher/quiz/ai-save', json={
        'mode': 'new_quiz',
        'title': 'Bad Quiz',
        'subject': 'Physics',
        'questions': [
            {
                'prompt': 'What is F=ma?',
                'question_type': 'single',
                'options': [
                    {'option_text': 'Newton 2nd Law', 'is_correct': False},
                    {'option_text': 'Ohm Law', 'is_correct': False},
                ]
            }
        ]
    })
    assert bad_res.status_code == 400
    assert bad_res.get_json()['success'] is False

    # 2. Valid payload: save new published AI quiz with subject, chapter, and multiple question types
    good_res = client.post('/teacher/quiz/ai-save', json={
        'mode': 'new_quiz',
        'title': 'AI Physics: Laws of Motion',
        'subject': 'Physics',
        'chapter': 'Chapter 2: Kinematics',
        'difficulty': 'medium',
        'duration_minutes': 20,
        'pass_marks': 2.0,
        'publish_now': True,
        'questions': [
            {
                'prompt': 'Which law states F = ma?',
                'question_type': 'single',
                'marks': 2.0,
                'explanation': 'Newton second law.',
                'options': [
                    {'option_text': 'Newton Second Law', 'is_correct': True},
                    {'option_text': 'Newton First Law', 'is_correct': False},
                ]
            },
            {
                'prompt': 'Velocity is a vector quantity.',
                'question_type': 'true_false',
                'marks': 1.0,
                'explanation': 'Velocity has magnitude and direction.',
                'options': [
                    {'option_text': 'True', 'is_correct': True},
                    {'option_text': 'False', 'is_correct': False},
                ]
            }
        ]
    })
    assert good_res.status_code == 200
    payload = good_res.get_json()
    assert payload['success'] is True
    quiz_id = payload['quiz_id']

    with app.app_context():
        quiz = db.session.get(Quiz, quiz_id)
        assert quiz is not None
        assert quiz.subject == 'Physics'
        assert quiz.chapter == 'Chapter 2: Kinematics'
        assert quiz.is_published is True
        assert quiz.total_marks == 3.0
        assert len(quiz.questions) == 2
        assert quiz.questions[0].subject == 'Physics'
        assert quiz.questions[0].chapter == 'Chapter 2: Kinematics'

        # 3. Student discovers and completes the AI-generated quiz
        with client.session_transaction() as sess:
            sess['user_id'] = student_user.id

        browse_res = client.get('/student/quizzes')
        assert browse_res.status_code == 200
        assert b'AI Physics: Laws of Motion' in browse_res.data

        attempt, err = ExamEngine.start_or_resume_attempt(quiz.id, student_user.id)
        assert err is None
        assert attempt is not None

        for q in quiz.questions:
            corr_ids = [o.id for o in q.options if o.is_correct]
            ok, _ = ExamEngine.save_student_answer(attempt.id, student_user.id, q.id, corr_ids)
            assert ok is True

        result, _ = ExamEngine.submit_and_evaluate(attempt.id, student_user.id)
        assert result is not None
        assert result.score_obtained == 3.0
        assert result.percentage == 100.0
        assert result.is_passed is True
