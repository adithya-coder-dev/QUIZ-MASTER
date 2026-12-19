import io
from unittest.mock import MagicMock, patch
import pymupdf

from app.models import db, User, Role, Quiz, Question, QuizAttempt, AIUsageLog
from app.services.demo_seeder import seed_demo_data, reset_demo_data, DEMO_TEACHER_PASSWORD, DEMO_STUDENT_PASSWORD
from app.services.gemini_service import GeminiService


def test_demo_seeder_idempotent_and_preserves_real_users(app, admin_user, student_user):
    with app.app_context():
        # First seed
        s1 = seed_demo_data()
        assert s1['teachers_created'] == 5
        assert s1['students_created'] == 30
        assert s1['quizzes_created'] == 15
        assert s1['questions_created'] >= 150
        assert s1['attempts_created'] >= 100

        # Second seed creates 0 duplicates
        s2 = seed_demo_data()
        assert all(v == 0 for v in s2.values())

        # Reset removes only demo accounts, preserving real users
        removed = reset_demo_data()
        assert removed['users_removed'] == 36
        assert removed['quizzes_removed'] == 15
        assert db.session.get(User, admin_user.id) is not None
        assert db.session.get(User, student_user.id) is not None


def test_demo_teacher_and_student_login_and_dashboards(client, app):
    with app.app_context():
        seed_demo_data()

    # Teacher login
    t_res = client.post('/auth/login', data={
        'username_or_email': 'demo_teacher_1',
        'password': DEMO_TEACHER_PASSWORD
    }, follow_redirects=True)
    assert t_res.status_code == 200
    assert b'Subject-Wise Performance' in t_res.data
    assert b'Top-Performing Students' in t_res.data
    assert b'AI Generation Usage' in t_res.data

    client.get('/auth/logout')

    # Student login
    s_res = client.post('/auth/login', data={
        'username_or_email': 'demo_student_01',
        'password': DEMO_STUDENT_PASSWORD
    }, follow_redirects=True)
    assert s_res.status_code == 200
    assert b'Score Trend' in s_res.data
    assert b'Subject-Wise Progress' in s_res.data


def test_gemini_caching_and_force_refresh(app, teacher_user):
    with app.app_context():
        app.config['GEMINI_API_KEY'] = 'AIzaSyTestFakeKeyForMocking'
        GeminiService._user_last_call.clear()
        GeminiService._cooldown_until = 0.0

        mock_resp = MagicMock()
        mock_resp.text = '[{"prompt":"What is Python?","question_type":"single","difficulty":"easy","explanation":"A language.","marks":1.0,"options":[{"option_text":"Language","is_correct":true},{"option_text":"Snake only","is_correct":false}]}]'
        mock_resp.usage_metadata = MagicMock(prompt_token_count=40, candidates_token_count=60)

        with patch('app.services.gemini_service.genai.Client') as mock_client_cls:
            mock_client = mock_client_cls.return_value
            mock_client.models.generate_content.return_value = mock_resp

            # 1st call: hits mocked SDK
            r1 = GeminiService.generate_questions_from_topic(
                topic='Python Basics', subject='Python Programming', difficulty='easy',
                num_questions=1, user_id=teacher_user.id
            )
            assert r1['success'] is True
            assert r1['cached'] is False
            assert mock_client.models.generate_content.call_count == 1

            # 2nd identical call: served from cache (SDK NOT called again)
            r2 = GeminiService.generate_questions_from_topic(
                topic='Python Basics', subject='Python Programming', difficulty='easy',
                num_questions=1, user_id=teacher_user.id
            )
            assert r2['success'] is True
            assert r2['cached'] is True
            assert mock_client.models.generate_content.call_count == 1

            # 3rd call with force_refresh=True: bypasses cache (wait out throttle first)
            GeminiService._user_last_call.clear()
            r3 = GeminiService.generate_questions_from_topic(
                topic='Python Basics', subject='Python Programming', difficulty='easy',
                num_questions=1, force_refresh=True, user_id=teacher_user.id
            )
            assert r3['success'] is True
            assert r3['cached'] is False
            assert mock_client.models.generate_content.call_count == 2

        usage = GeminiService.get_usage_summary(user_id=teacher_user.id)
        assert usage['total_requests'] == 3
        assert usage['cached'] == 1
        assert usage['successful'] == 2
        assert usage['provider_input_tokens'] == 80


def test_gemini_rate_limit_cooldown_and_throttle(app, teacher_user):
    with app.app_context():
        app.config['GEMINI_API_KEY'] = 'AIzaSyTestFakeKeyForMocking'
        GeminiService._user_last_call.clear()
        GeminiService._cooldown_until = 0.0

        with patch('app.services.gemini_service.genai.Client') as mock_client_cls:
            mock_client = mock_client_cls.return_value
            mock_client.models.generate_content.side_effect = Exception('429 RESOURCE_EXHAUSTED: quota exceeded limit: 0')

            r1 = GeminiService.generate_questions_from_topic(
                topic='Rate Limit Test', subject='CS', difficulty='easy',
                num_questions=1, force_refresh=True, user_id=teacher_user.id
            )
            assert r1['success'] is False
            assert r1['error'] == 'RATE_LIMIT_EXCEEDED'

            # Subsequent call should immediately hit cooldown without calling SDK
            r2 = GeminiService.generate_questions_from_topic(
                topic='Another Topic', subject='CS', difficulty='easy',
                num_questions=1, force_refresh=True, user_id=teacher_user.id
            )
            assert r2['success'] is False
            assert r2['error'] == 'COOLDOWN_ACTIVE'
            assert mock_client.models.generate_content.call_count == 1

        GeminiService._cooldown_until = 0.0


def test_pdf_hash_deduplication_and_chunking(client, app, teacher_user):
    # Create in-memory PDF
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), "Python Programming Chapter 1: Variables and Control Flow. Lists are mutable.")
    pdf_bytes = doc.tobytes()
    doc.close()

    with client.session_transaction() as sess:
        sess['user_id'] = teacher_user.id

    res1 = client.post('/ai/upload-pdf', data={
        'pdf_file': (io.BytesIO(pdf_bytes), 'notes.pdf')
    }, content_type='multipart/form-data')
    assert res1.status_code == 200
    d1 = res1.get_json()
    assert d1['success'] is True
    assert d1['reused'] is False

    res2 = client.post('/ai/upload-pdf', data={
        'pdf_file': (io.BytesIO(pdf_bytes), 'notes_copy.pdf')
    }, content_type='multipart/form-data')
    assert res2.status_code == 200
    d2 = res2.get_json()
    assert d2['success'] is True
    assert d2['reused'] is True
    assert d2['file_id'] == d1['file_id']

    # Chunking selects within max_chars
    big_text = ("Intro paragraph. " * 200) + ("Python variables and lists. " * 200)
    chunked = GeminiService.select_relevant_chunks(big_text, focus_query='Python lists', max_chars=2500)
    assert len(chunked) <= 2500
    assert 'Python' in chunked
