from app.models import db, Quiz, Question

def test_create_and_publish_quiz(client, app, teacher_user):
    with client.session_transaction() as sess:
        sess['user_id'] = teacher_user.id

    # Create quiz
    res = client.post('/teacher/quiz/new', data={
        'title': 'Computer Science Algorithms',
        'subject': 'Computer Science',
        'description': 'Sorting, searching, and graph theory',
        'difficulty': 'hard',
        'duration_minutes': '45',
        'pass_marks': '5.0',
        'allow_explanations': '1',
        'allow_result_view': '1'
    }, follow_redirects=True)
    assert res.status_code == 200

    with app.app_context():
        quiz = Quiz.query.filter_by(title='Computer Science Algorithms').first()
        assert quiz is not None
        assert quiz.creator_id == teacher_user.id
        assert quiz.is_published is False

        # Add Question
        add_q_res = client.post(f'/teacher/quiz/{quiz.id}/questions/add', data={
            'prompt': 'What is the average time complexity of QuickSort?',
            'question_type': 'single',
            'marks': '2.0',
            'difficulty': 'medium',
            'explanation': 'QuickSort runs in O(n log n) expected time on random pivots.',
            'option_text[]': ['O(n log n)', 'O(n^2)', 'O(n)', 'O(1)'],
            'is_correct[]': ['0']
        }, follow_redirects=True)
        assert add_q_res.status_code == 200

        # Verify Question added
        quiz = Quiz.query.get(quiz.id)
        assert len(quiz.questions) == 1
        assert quiz.questions[0].marks == 2.0
        assert quiz.total_marks == 2.0

        # Toggle Publish
        pub_res = client.post(f'/teacher/quiz/{quiz.id}/toggle-publish', follow_redirects=True)
        assert pub_res.status_code == 200

        quiz = Quiz.query.get(quiz.id)
        assert quiz.is_published is True

def test_duplicate_and_delete_question(client, app, teacher_user, sample_quiz):
    with client.session_transaction() as sess:
        sess['user_id'] = teacher_user.id

    with app.app_context():
        orig_q = sample_quiz.questions[0]
        orig_q_id = orig_q.id

        # Duplicate
        dup_res = client.post(f'/teacher/question/{orig_q_id}/duplicate', follow_redirects=True)
        assert dup_res.status_code == 200

        refreshed_quiz = Quiz.query.get(sample_quiz.id)
        assert len(refreshed_quiz.questions) == 3

        # Delete original
        del_res = client.post(f'/teacher/question/{orig_q_id}/delete', follow_redirects=True)
        assert del_res.status_code == 200

        refreshed_quiz = Quiz.query.get(sample_quiz.id)
        assert len(refreshed_quiz.questions) == 2
