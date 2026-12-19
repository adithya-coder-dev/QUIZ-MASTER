import json
from app.models import db, Quiz, Question, QuestionOption, QuizAttempt, StudentAnswer, QuizResult, utcnow

class ExamEngine:
    @staticmethod
    def start_or_resume_attempt(quiz_id, student_id):
        quiz = Quiz.query.get_or_404(quiz_id)
        if not quiz.is_published:
            return None, "This quiz is currently unpublished."

        now = utcnow()
        if quiz.start_time and now < quiz.start_time:
            return None, "This quiz is not yet active."
        if quiz.end_time and now > quiz.end_time:
            return None, "This quiz deadline has passed."

        # Check for existing incomplete attempt
        active_attempt = QuizAttempt.query.filter_by(
            quiz_id=quiz.id,
            student_id=student_id,
            is_completed=False
        ).first()

        if active_attempt:
            # Check server-side expiration
            if active_attempt.has_expired():
                # Auto-submit expired attempt
                result = ExamEngine.submit_and_evaluate(active_attempt.id, student_id, is_timeout=True)
                return None, "Your allocated examination time expired and your attempt was automatically finalized."
            return active_attempt, None

        # Check if student already has a completed attempt
        completed_attempt = QuizAttempt.query.filter_by(
            quiz_id=quiz.id,
            student_id=student_id,
            is_completed=True
        ).first()

        if completed_attempt:
            return None, "You have already completed this examination."

        # Create new attempt
        allocated_seconds = quiz.duration_minutes * 60
        new_attempt = QuizAttempt(
            quiz_id=quiz.id,
            student_id=student_id,
            start_time=now,
            allocated_duration_seconds=allocated_seconds,
            is_completed=False,
            status='in_progress'
        )
        db.session.add(new_attempt)
        db.session.commit()

        # Initialize blank answer slots for each question
        for q in quiz.questions:
            student_ans = StudentAnswer(
                attempt_id=new_attempt.id,
                question_id=q.id,
                selected_options='[]',
                is_marked_for_review=False
            )
            db.session.add(student_ans)
        db.session.commit()

        return new_attempt, None

    @staticmethod
    def save_student_answer(attempt_id, student_id, question_id, selected_option_ids, is_review=False):
        attempt = QuizAttempt.query.filter_by(id=attempt_id, student_id=student_id).first()
        if not attempt:
            return False, "Invalid attempt session."

        if attempt.is_completed or attempt.has_expired():
            if not attempt.is_completed:
                ExamEngine.submit_and_evaluate(attempt_id, student_id, is_timeout=True)
            return False, "Examination time has expired."

        # Verify question belongs to the attempt's quiz
        question = Question.query.filter_by(id=question_id, quiz_id=attempt.quiz_id).first()
        if not question:
            return False, "Question does not belong to this quiz."

        # Filter option IDs to ensure they belong to this question
        valid_opts = QuestionOption.query.filter_by(question_id=question_id).all()
        valid_ids = {opt.id for opt in valid_opts}
        sanitized_ids = [int(oid) for oid in selected_option_ids if int(oid) in valid_ids]

        # Update or create answer record
        answer = StudentAnswer.query.filter_by(attempt_id=attempt.id, question_id=question_id).first()
        if not answer:
            answer = StudentAnswer(attempt_id=attempt.id, question_id=question_id)
            db.session.add(answer)

        answer.set_selected_option_ids(sanitized_ids)
        answer.is_marked_for_review = bool(is_review)
        answer.answered_at = utcnow()
        db.session.commit()

        return True, "Answer saved successfully."

    @staticmethod
    def submit_and_evaluate(attempt_id, student_id, is_timeout=False):
        attempt = QuizAttempt.query.filter_by(id=attempt_id, student_id=student_id).first()
        if not attempt:
            return None, "Attempt not found."

        if attempt.is_completed and attempt.result:
            return attempt.result, "Already submitted."

        quiz = attempt.quiz
        questions = quiz.questions

        total_questions = len(questions)
        answered_questions = 0
        correct_answers = 0
        incorrect_answers = 0
        unanswered_questions = 0
        score_obtained = 0.0
        maximum_score = 0.0

        for q in questions:
            maximum_score += q.marks
            ans_record = StudentAnswer.query.filter_by(attempt_id=attempt.id, question_id=q.id).first()
            selected_ids = set(ans_record.get_selected_option_ids()) if ans_record else set()

            correct_options = {opt.id for opt in q.options if opt.is_correct}

            if not selected_ids:
                unanswered_questions += 1
                if ans_record:
                    ans_record.is_correct = False
                    ans_record.marks_obtained = 0.0
                continue

            answered_questions += 1

            # Check question correctness
            if q.question_type in ['single', 'true_false']:
                if selected_ids == correct_options:
                    ans_record.is_correct = True
                    ans_record.marks_obtained = q.marks
                    score_obtained += q.marks
                    correct_answers += 1
                else:
                    ans_record.is_correct = False
                    neg_deduction = 0.0
                    if quiz.negative_marking:
                        neg_rate = q.negative_marks if q.negative_marks > 0 else (q.marks * quiz.negative_mark_rate)
                        neg_deduction = neg_rate
                    ans_record.marks_obtained = -neg_deduction
                    score_obtained -= neg_deduction
                    incorrect_answers += 1

            elif q.question_type == 'multiple':
                if selected_ids == correct_options:
                    ans_record.is_correct = True
                    ans_record.marks_obtained = q.marks
                    score_obtained += q.marks
                    correct_answers += 1
                else:
                    ans_record.is_correct = False
                    neg_deduction = 0.0
                    if quiz.negative_marking:
                        neg_rate = q.negative_marks if q.negative_marks > 0 else (q.marks * quiz.negative_mark_rate)
                        neg_deduction = neg_rate
                    ans_record.marks_obtained = -neg_deduction
                    score_obtained -= neg_deduction
                    incorrect_answers += 1

        # Prevent negative total score below zero
        score_obtained = max(0.0, round(score_obtained, 2))
        maximum_score = max(1.0, round(maximum_score, 2))
        percentage = round((score_obtained / maximum_score) * 100.0, 2)
        is_passed = score_obtained >= quiz.pass_marks

        # Finalize attempt status
        attempt.is_completed = True
        attempt.end_time = utcnow()
        attempt.status = 'timed_out' if is_timeout else 'completed'

        # Create or update QuizResult
        result = QuizResult.query.filter_by(attempt_id=attempt.id).first()
        if not result:
            result = QuizResult(
                attempt_id=attempt.id,
                quiz_id=quiz.id,
                student_id=student_id,
                total_questions=total_questions,
                answered_questions=answered_questions,
                correct_answers=correct_answers,
                incorrect_answers=incorrect_answers,
                unanswered_questions=unanswered_questions,
                score_obtained=score_obtained,
                maximum_score=maximum_score,
                percentage=percentage,
                is_passed=is_passed,
                completed_at=utcnow()
            )
            db.session.add(result)
        else:
            result.total_questions = total_questions
            result.answered_questions = answered_questions
            result.correct_answers = correct_answers
            result.incorrect_answers = incorrect_answers
            result.unanswered_questions = unanswered_questions
            result.score_obtained = score_obtained
            result.maximum_score = maximum_score
            result.percentage = percentage
            result.is_passed = is_passed

        db.session.commit()
        return result, "Submitted successfully."
