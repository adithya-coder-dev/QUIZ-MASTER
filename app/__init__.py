from flask import Flask, render_template, redirect, url_for, session, g
from flask_wtf.csrf import CSRFProtect
from config import Config
from app.models import db, User, Notification, ApplicationSetting

csrf = CSRFProtect()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Initialize extensions
    db.init_app(app)
    csrf.init_app(app)

    # Register Blueprints
    from app.auth import auth_bp
    from app.student import student_bp
    from app.teacher import teacher_bp
    from app.admin import admin_bp
    from app.ai import ai_bp

    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(student_bp, url_prefix='/student')
    app.register_blueprint(teacher_bp, url_prefix='/teacher')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(ai_bp, url_prefix='/ai')

    # Load current user before each request
    @app.before_request
    def load_logged_in_user():
        user_id = session.get('user_id')
        if user_id is None:
            g.user = None
        else:
            g.user = db.session.get(User, user_id)
            if g.user and not g.user.is_active:
                session.clear()
                g.user = None

    # Context processors for all Jinja2 templates
    @app.context_processor
    def inject_context():
        unread_notifications = 0
        if getattr(g, 'user', None):
            unread_notifications = Notification.query.filter_by(
                user_id=g.user.id, is_read=False
            ).count()
        
        return {
            'current_user': getattr(g, 'user', None),
            'unread_notifications_count': unread_notifications,
            'app_name': 'Quiz Master',
            'theme_color': 'midnight-blue'
        }

    # Root landing route
    @app.route('/')
    def index():
        if getattr(g, 'user', None):
            if g.user.role.name == 'student':
                return redirect(url_for('student.dashboard'))
            elif g.user.role.name == 'teacher':
                return redirect(url_for('teacher.dashboard'))
            elif g.user.role.name == 'admin':
                return redirect(url_for('admin.dashboard'))
        return redirect(url_for('auth.login'))

    # Custom Error Handlers
    @app.errorhandler(404)
    def page_not_found(e):
        return render_template('errors/404.html'), 404

    @app.errorhandler(403)
    def forbidden(e):
        return render_template('errors/403.html'), 403

    @app.errorhandler(500)
    def internal_server_error(e):
        return render_template('errors/500.html'), 500

    return app
