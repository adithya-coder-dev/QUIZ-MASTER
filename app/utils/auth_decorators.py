from functools import wraps
from flask import g, redirect, url_for, flash, abort, request
from app.models import db, AuditLog

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if getattr(g, 'user', None) is None:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('auth.login', next=request.path))
        return f(*args, **kwargs)
    return decorated_function

def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if getattr(g, 'user', None) is None:
                flash('Please log in to access this page.', 'warning')
                return redirect(url_for('auth.login', next=request.path))
            if g.user.role.name not in allowed_roles:
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def student_required(f):
    return role_required('student')(f)

def teacher_required(f):
    return role_required('teacher')(f)

def admin_required(f):
    return role_required('admin')(f)

def log_audit_event(action, resource_type, resource_id=None, details=None):
    try:
        user_id = g.user.id if getattr(g, 'user', None) else None
        ip_addr = request.remote_addr if request else None
        entry = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=ip_addr
        )
        db.session.add(entry)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        # Fail silently for logging without breaking critical path
        print(f"Audit log error: {e}")
