from datetime import datetime
from flask import render_template, redirect, url_for, flash, request, g, abort
from app.admin import admin_bp
from app.models import db, User, Role, Quiz, QuizAttempt, QuizResult, AuditLog, ApplicationSetting
from app.utils.auth_decorators import admin_required, log_audit_event

@admin_bp.route('/dashboard')
@admin_required
def dashboard():
    total_users = User.query.count()
    student_role = Role.query.filter_by(name='student').first()
    teacher_role = Role.query.filter_by(name='teacher').first()

    total_students = User.query.filter_by(role_id=student_role.id).count() if student_role else 0
    total_teachers = User.query.filter_by(role_id=teacher_role.id).count() if teacher_role else 0
    total_quizzes = Quiz.query.count()
    total_attempts = QuizAttempt.query.count()

    recent_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(10).all()
    recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()

    return render_template(
        'admin/dashboard.html',
        total_users=total_users,
        total_students=total_students,
        total_teachers=total_teachers,
        total_quizzes=total_quizzes,
        total_attempts=total_attempts,
        recent_logs=recent_logs,
        recent_users=recent_users
    )


@admin_bp.route('/users')
@admin_required
def users_list():
    role_filter = request.args.get('role', '').strip()
    search = request.args.get('q', '').strip()

    query = User.query

    if role_filter:
        role_obj = Role.query.filter_by(name=role_filter).first()
        if role_obj:
            query = query.filter_by(role_id=role_obj.id)

    if search:
        query = query.filter(
            User.username.ilike(f'%{search}%') |
            User.email.ilike(f'%{search}%') |
            User.full_name.ilike(f'%{search}%')
        )

    users = query.order_by(User.created_at.desc()).all()
    roles = Role.query.all()

    return render_template('admin/users.html', users=users, roles=roles, current_role=role_filter, current_search=search)


@admin_bp.route('/user/<int:user_id>/toggle-status', methods=['POST'])
@admin_required
def toggle_user_status(user_id):
    if user_id == g.user.id:
        flash('You cannot deactivate your own administrative account.', 'warning')
        return redirect(url_for('admin.users_list'))

    user = User.query.get_or_404(user_id)
    user.is_active = not user.is_active
    db.session.commit()

    action_text = "activated" if user.is_active else "deactivated"
    log_audit_event('user_status_changed', 'user', user.id, f'Admin changed {user.username} status to {action_text}')
    flash(f'User {user.username} has been {action_text}.', 'success')
    return redirect(url_for('admin.users_list'))


@admin_bp.route('/quizzes')
@admin_required
def quizzes_list():
    quizzes = Quiz.query.order_by(Quiz.created_at.desc()).all()
    return render_template('admin/quizzes.html', quizzes=quizzes)


@admin_bp.route('/quiz/<int:quiz_id>/toggle-publish', methods=['POST'])
@admin_required
def admin_toggle_publish(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    quiz.is_published = not quiz.is_published
    db.session.commit()

    status_str = "published" if quiz.is_published else "unpublished"
    log_audit_event('admin_quiz_toggle', 'quiz', quiz.id, f'Admin toggled quiz {quiz.id} to {status_str}')
    flash(f'Quiz "{quiz.title}" is now {status_str}.', 'info')
    return redirect(url_for('admin.quizzes_list'))


@admin_bp.route('/audit-logs')
@admin_required
def audit_logs():
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(150).all()
    return render_template('admin/audit_logs.html', logs=logs)


@admin_bp.route('/settings', methods=['GET', 'POST'])
@admin_required
def settings():
    if request.method == 'POST':
        announcement = request.form.get('site_announcement', '').strip()
        allow_reg = request.form.get('allow_public_registration', 'true')
        gemini_model = request.form.get('gemini_model', 'gemini-3.5-flash-lite').strip()

        ApplicationSetting.set_value('site_announcement', announcement, 'Global system announcement banner')
        ApplicationSetting.set_value('allow_public_registration', allow_reg, 'Allow new user registration')
        ApplicationSetting.set_value('gemini_model', gemini_model, 'Active Google Gemini Model Identifier')

        log_audit_event('settings_updated', 'application_setting', None, 'Admin updated global application settings.')
        flash('Application settings saved successfully.', 'success')
        return redirect(url_for('admin.settings'))

    announcement = ApplicationSetting.get_value('site_announcement', '')
    allow_reg = ApplicationSetting.get_value('allow_public_registration', 'true')
    gemini_model = ApplicationSetting.get_value('gemini_model', 'gemini-3.5-flash-lite')

    return render_template(
        'admin/settings.html',
        site_announcement=announcement,
        allow_public_registration=allow_reg,
        gemini_model=gemini_model
    )
