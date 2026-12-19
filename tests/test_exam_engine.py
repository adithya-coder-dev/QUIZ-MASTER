from datetime import datetime, timedelta
from app.models import db, QuizAttempt, StudentAnswer, QuizResult
from app.services.exam_engine import ExamEngine

def test_full_examination_workflow(app, student_user, sample_quiz):
    with app.app_context():
        # 1. Start attempt
        attempt, err = ExamEngine.start_or_resume_attempt(sample_quiz.id, student_user.id)
        assert err is None
        assert attempt is not None
        assert attempt.is_completed is False
        assert attempt.status == 'in_progress'

        # Verify answer placeholders were created
        saved_answers = attempt.student_answers.all()
        assert len(saved_answers) == len(sample_quiz.questions)

        # 2. Autosave Answer for Question 1 (Correct: Mitochondria)
        q1 = sample_quiz.questions[0]
        correct_opt = [opt.id for opt in q1.options if opt.is_correct][0]

        ok, msg = ExamEngine.save_student_answer(
            attempt_id=attempt.id,
            student_id=student_user.id,
            question_id=q1.id,
            selected_option_ids=[correct_opt],
            is_review=False
        )
        assert ok is True

        # Verify saved state in DB
        ans_record = StudentAnswer.query.filter_by(attempt_id=attempt.id, question_id=q1.id).first()
        assert ans_record.get_selected_option_ids() == [correct_opt]

        # 3. Autosave Answer for Question 2 (Correct: False)
        q2 = sample_quiz.questions[1]
        correct_opt_q2 = [opt.id for opt in q2.options if opt.is_correct][0]

        ok2, msg2 = ExamEngine.save_student_answer(
            attempt_id=attempt.id,
            student_id=student_user.id,
            question_id=q2.id,
            selected_option_ids=[correct_opt_q2],
            is_review=True
        )
        assert ok2 is True

        ans_q2 = StudentAnswer.query.filter_by(attempt_id=attempt.id, question_id=q2.id).first()
        assert ans_q2.is_marked_for_review is True

        # 4. Final Submit and Evaluation
        result, submit_msg = ExamEngine.submit_and_evaluate(attempt.id, student_user.id)
        assert result is not None
        assert result.total_questions == 2
        assert result.answered_questions == 2
        assert result.correct_answers == 2
        assert result.incorrect_answers == 0
        assert result.score_obtained == 3.0  # 2.0 + 1.0
        assert result.maximum_score == 3.0
        assert result.percentage == 100.0
        assert result.is_passed is True

        # Attempt marked completed
        refreshed_attempt = QuizAttempt.query.get(attempt.id)
        assert refreshed_attempt.is_completed is True
        assert refreshed_attempt.status == 'completed'

def test_negative_marking_evaluation(app, student_user, sample_quiz):
    with app.app_context():
        # Enable negative marking on sample quiz
        sample_quiz.negative_marking = True
        sample_quiz.negative_mark_rate = 0.5 # 50% deduction
        db.session.commit()

        attempt, err = ExamEngine.start_or_resume_attempt(sample_quiz.id, student_user.id)
        assert attempt is not None

        # Choose incorrect option for Q1 (Q1 marks = 2.0, penalty = 1.0)
        q1 = sample_quiz.questions[0]
        wrong_opt = [opt.id for opt in q1.options if not opt.is_correct][0]

        ExamEngine.save_student_answer(
            attempt_id=attempt.id,
            student_id=student_user.id,
            question_id=q1.id,
            selected_option_ids=[wrong_opt]
        )

        # Choose correct option for Q2 (Q2 marks = 1.0)
        q2 = sample_quiz.questions[1]
        correct_opt_q2 = [opt.id for opt in q2.options if opt.is_correct][0]

        ExamEngine.save_student_answer(
            attempt_id=attempt.id,
            student_id=student_user.id,
            question_id=q2.id,
            selected_option_ids=[correct_opt_q2]
        )

        result, msg = ExamEngine.submit_and_evaluate(attempt.id, student_user.id)
        assert result is not None
        assert result.correct_answers == 1
        assert result.incorrect_answers == 1
        # Q2 gives +1.0, Q1 deducts -1.0 -> 0.0 total score
        assert result.score_obtained == 0.0
        assert result.percentage == 0.0
        assert result.is_passed is False

def test_duplicate_submission_prevention(app, student_user, sample_quiz):
    with app.app_context():
        attempt, _ = ExamEngine.start_or_resume_attempt(sample_quiz.id, student_user.id)
        result1, _ = ExamEngine.submit_and_evaluate(attempt.id, student_user.id)
        assert result1 is not None

        # Try to start another attempt on same quiz
        attempt2, err = ExamEngine.start_or_resume_attempt(sample_quiz.id, student_user.id)
        assert attempt2 is None
        assert "already completed" in err
