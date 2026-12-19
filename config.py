import os
from pathlib import Path
from dotenv import load_dotenv

basedir = Path(__file__).resolve().parent
load_dotenv(basedir / '.env')

class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', 'quizmaster-production-grade-secure-key-2026')
    
    # SQLite Database configured persistently with absolute path
    instance_dir = basedir / 'instance'
    instance_dir.mkdir(parents=True, exist_ok=True)
    
    db_env = os.getenv('DATABASE_URL', '')
    if not db_env or 'instance/quizmaster.db' in db_env or 'sqlite:///quizmaster.db' in db_env:
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{instance_dir / 'quizmaster.db'}"
    else:
        SQLALCHEMY_DATABASE_URI = db_env
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Upload configurations (for PDF course materials)
    UPLOAD_FOLDER = instance_dir / 'uploads'
    UPLOAD_FOLDER.mkdir(exist_ok=True)
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max upload
    ALLOWED_EXTENSIONS = {'pdf'}

    # Google Gemini AI Integration
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '').strip()
    GEMINI_MODEL = os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite')

    # Security settings
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    WTF_CSRF_TIME_LIMIT = 3600

class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False
    SECRET_KEY = 'test-secret-key'
