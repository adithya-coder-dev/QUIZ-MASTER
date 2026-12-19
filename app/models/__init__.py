from datetime import datetime, timezone
import json
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

def utcnow():
    """Return timezone-naive UTC datetime for SQLite compatibility."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

class Role(db.Model):
    __tablename__ = 'role'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255))
    users = db.relationship('User', back_populates='role', lazy='dynamic')

    def __repr__(self):
        return f'<Role {self.name}>'


class User(db.Model):
    __tablename__ = 'user'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey('role.id'), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    role = db.relationship('Role', back_populates='users')
    quizzes = db.relationship('Quiz', back_populates='creator', lazy='dynamic', cascade='all, delete-orphan')
    attempts = db.relationship('QuizAttempt', back_populates='student', lazy='dynamic', cascade='all, delete-orphan')
    question_banks = db.relationship('QuestionBank', back_populates='teacher', lazy='dynamic', cascade='all, delete-orphan')
    uploaded_files = db.relationship('UploadedFile', back_populates='uploader', lazy='dynamic', cascade='all, delete-orphan')
    notifications = db.relationship('Notification', back_populates='user', lazy='dynamic', cascade='all, delete-orphan')
    audit_logs = db.relationship('AuditLog', back_populates='user', lazy='dynamic')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def has_role(self, role_name):
        return self.role is not None and self.role.name == role_name

    def __repr__(self):
        return f'<User {self.username} ({self.role.name if self.role else "No Role"})>'


class Quiz(db.Model):
    __tablename__ = 'quiz'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    subject = db.Column(db.String(100), nullable=False, index=True)
    chapter = db.Column(db.String(120), nullable=True, index=True)
    difficulty = db.Column(db.String(20), default='medium', nullable=False)  # easy, medium, hard
    creator_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    duration_minutes = db.Column(db.Integer, default=30, nullable=False)
    total_marks = db.Column(db.Float, default=0.0)
    pass_marks = db.Column(db.Float, default=0.0)
    is_published = db.Column(db.Boolean, default=False, nullable=False)
    allow_explanations = db.Column(db.Boolean, default=True, nullable=False)
    allow_result_view = db.Column(db.Boolean, default=True, nullable=False)
    negative_marking = db.Column(db.Boolean, default=False, nullable=False)
    negative_mark_rate = db.Column(db.Float, default=0.25)
    start_time = db.Column(db.DateTime, nullable=True)
    end_time = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    creator = db.relationship('User', back_populates='quizzes')
    questions = db.relationship('Question', back_populates='quiz', cascade='all, delete-orphan', order_by='Question.order_num')
    attempts = db.relationship('QuizAttempt', back_populates='quiz', cascade='all, delete-orphan', lazy='dynamic')
    results = db.relationship('QuizResult', back_populates='quiz', cascade='all, delete-orphan', lazy='dynamic')

    def calculate_total_marks(self):
        total = db.session.query(db.func.sum(Question.marks)).filter(Question.quiz_id == self.id).scalar()
        self.total_marks = float(total) if total is not None else 0.0
        return self.total_marks

    def __repr__(self):
        return f'<Quiz {self.id}: {self.title}>'


class QuestionBank(db.Model):
    __tablename__ = 'question_bank'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    teacher_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    teacher = db.relationship('User', back_populates='question_banks')
    questions = db.relationship('Question', back_populates='bank', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<QuestionBank {self.id}: {self.name}>'


class Question(db.Model):
    __tablename__ = 'question'
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id', ondelete='CASCADE'), nullable=True)
    bank_id = db.Column(db.Integer, db.ForeignKey('question_bank.id', ondelete='SET NULL'), nullable=True)
    subject = db.Column(db.String(100), nullable=True, index=True)
    chapter = db.Column(db.String(120), nullable=True, index=True)
    prompt = db.Column(db.Text, nullable=False)
    description = db.Column(db.Text, nullable=True)
    question_type = db.Column(db.String(20), default='single', nullable=False)  # 'single', 'multiple', 'true_false'
    marks = db.Column(db.Float, default=1.0, nullable=False)
    negative_marks = db.Column(db.Float, default=0.0)
    difficulty = db.Column(db.String(20), default='medium')
    explanation = db.Column(db.Text, nullable=True)
    image_url = db.Column(db.String(255), nullable=True)
    order_num = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    # Relationships
    quiz = db.relationship('Quiz', back_populates='questions')
    bank = db.relationship('QuestionBank', back_populates='questions')
    options = db.relationship('QuestionOption', back_populates='question', cascade='all, delete-orphan', order_by='QuestionOption.order_num')
    student_answers = db.relationship('StudentAnswer', back_populates='question', cascade='all, delete-orphan', lazy='dynamic')

    def __repr__(self):
        return f'<Question {self.id}: {self.prompt[:30]}...>'


class QuestionOption(db.Model):
    __tablename__ = 'question_option'
    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey('question.id', ondelete='CASCADE'), nullable=False)
    option_text = db.Column(db.Text, nullable=False)
    is_correct = db.Column(db.Boolean, default=False, nullable=False)
    order_num = db.Column(db.Integer, default=0)

    question = db.relationship('Question', back_populates='options')

    def __repr__(self):
        return f'<QuestionOption {self.id}: {self.option_text[:20]} ({self.is_correct})>'


class QuizAttempt(db.Model):
    __tablename__ = 'quiz_attempt'
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id', ondelete='CASCADE'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    start_time = db.Column(db.DateTime, default=utcnow, nullable=False)
    end_time = db.Column(db.DateTime, nullable=True)
    allocated_duration_seconds = db.Column(db.Integer, nullable=False)
    is_completed = db.Column(db.Boolean, default=False, nullable=False)
    status = db.Column(db.String(20), default='in_progress', nullable=False)  # in_progress, completed, timed_out

    # Relationships
    quiz = db.relationship('Quiz', back_populates='attempts')
    student = db.relationship('User', back_populates='attempts')
    student_answers = db.relationship('StudentAnswer', back_populates='attempt', cascade='all, delete-orphan', lazy='dynamic')
    result = db.relationship('QuizResult', back_populates='attempt', uselist=False, cascade='all, delete-orphan')

    def remaining_seconds(self):
        if self.is_completed:
            return 0
        elapsed = (utcnow() - self.start_time).total_seconds()
        remaining = self.allocated_duration_seconds - elapsed
        return max(0, int(remaining))

    def has_expired(self):
        return self.remaining_seconds() <= 0

    def __repr__(self):
        return f'<QuizAttempt {self.id} (Quiz {self.quiz_id}, Student {self.student_id})>'


class StudentAnswer(db.Model):
    __tablename__ = 'student_answer'
    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey('quiz_attempt.id', ondelete='CASCADE'), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey('question.id', ondelete='CASCADE'), nullable=False)
    selected_options = db.Column(db.Text, default='[]')  # JSON array of selected QuestionOption IDs
    is_marked_for_review = db.Column(db.Boolean, default=False)
    is_correct = db.Column(db.Boolean, nullable=True)
    marks_obtained = db.Column(db.Float, default=0.0)
    answered_at = db.Column(db.DateTime, default=utcnow)

    attempt = db.relationship('QuizAttempt', back_populates='student_answers')
    question = db.relationship('Question', back_populates='student_answers')

    def get_selected_option_ids(self):
        try:
            return json.loads(self.selected_options) if self.selected_options else []
        except (ValueError, TypeError):
            return []

    def set_selected_option_ids(self, ids):
        self.selected_options = json.dumps(ids)

    def __repr__(self):
        return f'<StudentAnswer Attempt:{self.attempt_id} Q:{self.question_id}>'


class QuizResult(db.Model):
    __tablename__ = 'quiz_result'
    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey('quiz_attempt.id', ondelete='CASCADE'), unique=True, nullable=False)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id', ondelete='CASCADE'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    total_questions = db.Column(db.Integer, nullable=False)
    answered_questions = db.Column(db.Integer, nullable=False)
    correct_answers = db.Column(db.Integer, nullable=False)
    incorrect_answers = db.Column(db.Integer, nullable=False)
    unanswered_questions = db.Column(db.Integer, nullable=False)
    score_obtained = db.Column(db.Float, nullable=False)
    maximum_score = db.Column(db.Float, nullable=False)
    percentage = db.Column(db.Float, nullable=False)
    is_passed = db.Column(db.Boolean, default=False, nullable=False)
    completed_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    attempt = db.relationship('QuizAttempt', back_populates='result')
    quiz = db.relationship('Quiz', back_populates='results')
    student = db.relationship('User')

    def __repr__(self):
        return f'<QuizResult {self.id}: {self.score_obtained}/{self.maximum_score} ({self.percentage:.1f}%)>'


class UploadedFile(db.Model):
    __tablename__ = 'uploaded_file'
    id = db.Column(db.Integer, primary_key=True)
    uploader_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    filepath = db.Column(db.String(500), nullable=False)
    filesize = db.Column(db.Integer, nullable=False)
    file_type = db.Column(db.String(50), default='application/pdf')
    file_hash = db.Column(db.String(64), nullable=True, index=True)
    extracted_text = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    uploader = db.relationship('User', back_populates='uploaded_files')

    def __repr__(self):
        return f'<UploadedFile {self.filename}>'


class Notification(db.Model):
    __tablename__ = 'notification'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(30), default='info')  # info, success, warning, exam
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    link = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship('User', back_populates='notifications')

    def __repr__(self):
        return f'<Notification {self.title}>'


class AuditLog(db.Model):
    __tablename__ = 'audit_log'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    resource_type = db.Column(db.String(50), nullable=False)
    resource_id = db.Column(db.Integer, nullable=True)
    details = db.Column(db.Text, nullable=True)
    ip_address = db.Column(db.String(45), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship('User', back_populates='audit_logs')

    def __repr__(self):
        return f'<AuditLog {self.action} on {self.resource_type}>'


class ApplicationSetting(db.Model):
    __tablename__ = 'application_setting'
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(50), unique=True, nullable=False)
    value = db.Column(db.Text, nullable=True)
    description = db.Column(db.String(255))
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    @classmethod
    def get_value(cls, key, default=None):
        setting = cls.query.filter_by(key=key).first()
        return setting.value if setting else default

    @classmethod
    def set_value(cls, key, value, description=None):
        setting = cls.query.filter_by(key=key).first()
        if not setting:
            setting = cls(key=key, value=value, description=description)
            db.session.add(setting)
        else:
            setting.value = value
            if description:
                setting.description = description
        db.session.commit()
        return setting

    def __repr__(self):
        return f'<Setting {self.key}={self.value}>'


class AIResponseCache(db.Model):
    __tablename__ = 'ai_response_cache'
    id = db.Column(db.Integer, primary_key=True)
    cache_key = db.Column(db.String(64), unique=True, nullable=False, index=True)
    model_name = db.Column(db.String(80), nullable=False)
    subject = db.Column(db.String(100), nullable=True)
    topic = db.Column(db.String(255), nullable=True)
    response_json = db.Column(db.Text, nullable=False)
    hit_count = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    last_accessed_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class AIUsageLog(db.Model):
    __tablename__ = 'ai_usage_log'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='SET NULL'), nullable=True)
    operation = db.Column(db.String(60), nullable=False)  # topic_gen, pdf_gen, regenerate, explain
    model_name = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(20), nullable=False)  # success, failed, cached, throttled, cooldown
    cache_hit = db.Column(db.Boolean, default=False, nullable=False)
    est_input_tokens = db.Column(db.Integer, default=0, nullable=False)
    est_output_tokens = db.Column(db.Integer, default=0, nullable=False)
    provider_input_tokens = db.Column(db.Integer, nullable=True)
    provider_output_tokens = db.Column(db.Integer, nullable=True)
    questions_requested = db.Column(db.Integer, default=0, nullable=False)
    questions_returned = db.Column(db.Integer, default=0, nullable=False)
    error_code = db.Column(db.String(60), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship('User')


def ensure_schema_columns():
    """Safely add new nullable columns to existing SQLite tables if missing."""
    inspector = db.inspect(db.engine)
    table_names = inspector.get_table_names()

    migrations = [
        ('quiz', 'chapter', 'VARCHAR(120)'),
        ('question', 'subject', 'VARCHAR(100)'),
        ('question', 'chapter', 'VARCHAR(120)'),
        ('uploaded_file', 'file_hash', 'VARCHAR(64)'),
    ]

    for table, col_name, col_type in migrations:
        if table in table_names:
            existing_cols = {c['name'] for c in inspector.get_columns(table)}
            if col_name not in existing_cols:
                db.session.execute(db.text(f'ALTER TABLE {table} ADD COLUMN {col_name} {col_type}'))
    db.session.commit()
