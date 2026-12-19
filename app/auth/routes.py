from flask import render_template, redirect, url_for, flash, request, session, g
from app.auth import auth_bp
from app.auth.forms import LoginForm, StudentRegisterForm, TeacherRegisterForm, ProfileForm, ChangePasswordForm
from app.models import db, User, Role
from app.utils.auth_decorators import login_required, log_audit_event

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if getattr(g, 'user', None):
        return redirect(url_for('index'))

    form = LoginForm()
    if form.validate_on_submit():
        identifier = form.username_or_email.data.strip()
        password = form.password.data

        user = User.query.filter(
            (User.username == identifier) | (User.email == identifier.lower())
        ).first()

        if user and user.check_password(password):
            if not user.is_active:
                flash('Your account has been deactivated. Please contact an administrator.', 'danger')
                return render_template('auth/login.html', form=form)

            session.clear()
            session['user_id'] = user.id
            session.permanent = form.remember.data
            g.user = user

            log_audit_event('login_success', 'user', user.id, f'User {user.username} logged in successfully.')

            next_page = request.args.get('next')
            if next_page and next_page.startswith('/'):
                return redirect(next_page)

            if user.has_role('student'):
                return redirect(url_for('student.dashboard'))
            elif user.has_role('teacher'):
                return redirect(url_for('teacher.dashboard'))
            elif user.has_role('admin'):
                return redirect(url_for('admin.dashboard'))
            return redirect(url_for('index'))
        else:
            flash('Invalid username/email or password.', 'danger')
            log_audit_event('login_failure', 'user', None, f'Failed login attempt for {identifier}')

    return render_template('auth/login.html', form=form)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if getattr(g, 'user', None):
        return redirect(url_for('index'))

    form = StudentRegisterForm()
    if form.validate_on_submit():
        student_role = Role.query.filter_by(name='student').first()
        if not student_role:
            student_role = Role(name='student', description='Quiz Student')
            db.session.add(student_role)
            db.session.commit()

        user = User(
            username=form.username.data.strip(),
            email=form.email.data.strip().lower(),
            full_name=form.full_name.data.strip(),
            role_id=student_role.id,
            is_active=True
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()

        log_audit_event('student_registered', 'user', user.id, f'New student registered: {user.username}')
        flash('Registration successful! Please log in with your credentials.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register.html', form=form)


@auth_bp.route('/register-teacher', methods=['GET', 'POST'])
def register_teacher():
    if getattr(g, 'user', None):
        return redirect(url_for('index'))

    form = TeacherRegisterForm()
    if form.validate_on_submit():
        teacher_role = Role.query.filter_by(name='teacher').first()
        if not teacher_role:
            teacher_role = Role(name='teacher', description='Educator / Instructor')
            db.session.add(teacher_role)
            db.session.commit()

        user = User(
            username=form.username.data.strip(),
            email=form.email.data.strip().lower(),
            full_name=form.full_name.data.strip(),
            role_id=teacher_role.id,
            is_active=True
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()

        log_audit_event('teacher_registered', 'user', user.id, f'New teacher registered: {user.username}')
        flash('Educator account created successfully! Please sign in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register_teacher.html', form=form)


@auth_bp.route('/logout')
def logout():
    if getattr(g, 'user', None):
        log_audit_event('logout', 'user', g.user.id, f'User {g.user.username} logged out.')
    session.clear()
    flash('You have been securely signed out.', 'info')
    return redirect(url_for('auth.login'))


@auth_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    profile_form = ProfileForm(obj=g.user)
    password_form = ChangePasswordForm()

    if profile_form.submit.data and profile_form.validate_on_submit():
        # Check email uniqueness if changed
        new_email = profile_form.email.data.strip().lower()
        if new_email != g.user.email:
            existing = User.query.filter_by(email=new_email).first()
            if existing:
                flash('This email address is already in use by another account.', 'danger')
                return render_template('auth/profile.html', profile_form=profile_form, password_form=password_form)

        g.user.full_name = profile_form.full_name.data.strip()
        g.user.email = new_email
        db.session.commit()
        log_audit_event('profile_update', 'user', g.user.id, 'User updated profile information.')
        flash('Profile details updated successfully.', 'success')
        return redirect(url_for('auth.profile'))

    return render_template('auth/profile.html', profile_form=profile_form, password_form=password_form)


@auth_bp.route('/change-password', methods=['POST'])
@login_required
def change_password():
    profile_form = ProfileForm(obj=g.user)
    password_form = ChangePasswordForm()

    if password_form.validate_on_submit():
        if not g.user.check_password(password_form.current_password.data):
            flash('Current password is incorrect.', 'danger')
            return render_template('auth/profile.html', profile_form=profile_form, password_form=password_form)

        g.user.set_password(password_form.new_password.data)
        db.session.commit()
        log_audit_event('password_change', 'user', g.user.id, 'User changed account password.')
        flash('Your password has been changed successfully.', 'success')
        return redirect(url_for('auth.profile'))

    return render_template('auth/profile.html', profile_form=profile_form, password_form=password_form)
