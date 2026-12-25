from app.models import User, Role

def test_student_registration(client, app):
    res = client.post('/auth/register', data={
        'username': 'new_student',
        'email': 'new_student@school.edu',
        'full_name': 'New Student',
        'password': 'SecurePassword123!',
        'confirm_password': 'SecurePassword123!'
    }, follow_redirects=True)
    assert res.status_code == 200

    with app.app_context():
        user = User.query.filter_by(username='new_student').first()
        assert user is not None
        assert user.role.name == 'student'
        assert user.check_password('SecurePassword123!')
        assert not user.check_password('WrongPass')

def test_teacher_registration(client, app):
    res = client.post('/auth/register-teacher', data={
        'username': 'new_teacher',
        'email': 'new_teacher@school.edu',
        'full_name': 'Prof. New Teacher',
        'password': 'TeacherPassword123!',
        'confirm_password': 'TeacherPassword123!'
    }, follow_redirects=True)
    assert res.status_code == 200

    with app.app_context():
        teacher = User.query.filter_by(username='new_teacher').first()
        assert teacher is not None
        assert teacher.role.name == 'teacher'

def test_login_and_logout(client, student_user):
    # Valid login
    res = client.post('/auth/login', data={
        'username_or_email': 'student_sam',
        'password': 'StudentPass123!'
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b"Student Learning Dashboard" in res.data or b"Dashboard" in res.data

    # Logout
    logout_res = client.get('/auth/logout', follow_redirects=True)
    assert logout_res.status_code == 200
    assert b"Sign In" in logout_res.data

def test_invalid_credentials(client, student_user):
    res = client.post('/auth/login', data={
        'username_or_email': 'student_sam',
        'password': 'IncorrectPassword'
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b"Invalid username/email or password" in res.data

def test_role_access_control(client, student_user, teacher_user):
    # Student cannot access teacher routes
    with client.session_transaction() as sess:
        sess['user_id'] = student_user.id

    res = client.get('/teacher/dashboard')
    assert res.status_code == 403

    # Student cannot access admin routes
    admin_res = client.get('/admin/dashboard')
    assert admin_res.status_code == 403

    # Teacher cannot access admin routes
    with client.session_transaction() as sess:
        sess['user_id'] = teacher_user.id

    teacher_admin_res = client.get('/admin/dashboard')
    assert teacher_admin_res.status_code == 403

    # Teacher CAN access teacher routes
    teacher_dash = client.get('/teacher/dashboard')
    assert teacher_dash.status_code == 200


def test_mobile_sidebar_sign_out_link(client, student_user):
    with client.session_transaction() as sess:
        sess['user_id'] = student_user.id

    res = client.get('/student/dashboard')
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    account_idx = html.find('Account Settings')
    mobile_logout_idx = html.find('class="nav-link nav-link--logout oui-mobile-only"')
    assert account_idx != -1
    assert mobile_logout_idx != -1
    assert account_idx < mobile_logout_idx
    assert 'href="/auth/logout"' in html[mobile_logout_idx - 40:mobile_logout_idx + 250]
    assert 'data-lucide="log-out"' in html[mobile_logout_idx:mobile_logout_idx + 250]
    assert 'Sign Out' in html[mobile_logout_idx:mobile_logout_idx + 250]
    assert 'oui-desktop-only' in html

