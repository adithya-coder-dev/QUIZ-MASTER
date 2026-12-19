import pytest
from app import create_app
from app.models import db, User, Role, Quiz, Question, QuestionOption
from config import TestingConfig

@pytest.fixture
def app():
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        # Seed baseline roles
        roles = [
            ('student', 'Student'),
            ('teacher', 'Teacher'),
            ('admin', 'Admin')
        ]
        for name, desc in roles:
            if not Role.query.filter_by(name=name).first():
                db.session.add(Role(name=name, description=desc))
        db.session.commit()

        yield app
        db.session.remove()
        db.drop_all()

@pytest.fixture
def client(app):
    return app.test_client()

@pytest.fixture
def student_user(app):
    role = Role.query.filter_by(name='student').first()
    user = User(
        username='student_sam',
        email='sam@university.edu',
        full_name='Sam Student',
        role_id=role.id,
        is_active=True
    )
    user.set_password('StudentPass123!')
    db.session.add(user)
    db.session.commit()
    return user

@pytest.fixture
def teacher_user(app):
    role = Role.query.filter_by(name='teacher').first()
    user = User(
        username='teacher_clara',
        email='clara@university.edu',
        full_name='Prof. Clara Oswald',
        role_id=role.id,
        is_active=True
    )
    user.set_password('TeacherPass123!')
    db.session.add(user)
    db.session.commit()
    return user

@pytest.fixture
def admin_user(app):
    role = Role.query.filter_by(name='admin').first()
    user = User(
        username='admin_boss',
        email='admin@university.edu',
        full_name='Admin Boss',
        role_id=role.id,
        is_active=True
    )
    user.set_password('AdminPass123!')
    db.session.add(user)
    db.session.commit()
    return user

@pytest.fixture
def sample_quiz(app, teacher_user):
    quiz = Quiz(
        title='Sample Biology Assessment',
        subject='Biology',
        description='A test of cellular concepts.',
        difficulty='medium',
        creator_id=teacher_user.id,
        duration_minutes=15,
        pass_marks=2.0,
        is_published=True,
        allow_explanations=True,
        allow_result_view=True,
        negative_marking=False
    )
    db.session.add(quiz)
    db.session.commit()

    # Question 1: Single choice (marks=2.0)
    q1 = Question(
        quiz_id=quiz.id,
        prompt='What is the powerhouse of the cell?',
        question_type='single',
        marks=2.0,
        explanation='Mitochondria generate ATP.',
        order_num=1
    )
    db.session.add(q1)
    db.session.flush()

    opt1 = QuestionOption(question_id=q1.id, option_text='Mitochondria', is_correct=True, order_num=1)
    opt2 = QuestionOption(question_id=q1.id, option_text='Nucleus', is_correct=False, order_num=2)
    opt3 = QuestionOption(question_id=q1.id, option_text='Ribosome', is_correct=False, order_num=3)
    db.session.add_all([opt1, opt2, opt3])

    # Question 2: True/False (marks=1.0)
    q2 = Question(
        quiz_id=quiz.id,
        prompt='DNA is composed of amino acids.',
        question_type='true_false',
        marks=1.0,
        explanation='DNA is composed of nucleotides, not amino acids.',
        order_num=2
    )
    db.session.add(q2)
    db.session.flush()

    opt2_1 = QuestionOption(question_id=q2.id, option_text='True', is_correct=False, order_num=1)
    opt2_2 = QuestionOption(question_id=q2.id, option_text='False', is_correct=True, order_num=2)
    db.session.add_all([opt2_1, opt2_2])

    quiz.calculate_total_marks()
    db.session.commit()
    return quiz
