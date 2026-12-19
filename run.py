import os
import sys
import click
from app import create_app
from app.models import db, Role, User, ApplicationSetting, ensure_schema_columns

app = create_app()

def bootstrap_defaults():
    with app.app_context():
        db.create_all()
        ensure_schema_columns()
        baseline_roles = [
            ('student', 'Student taking examinations and viewing scorecards'),
            ('teacher', 'Instructor authoring quizzes and reviewing cohort analytics'),
            ('admin', 'Platform administrator managing users and system integrity')
        ]
        for r_name, r_desc in baseline_roles:
            if not Role.query.filter_by(name=r_name).first():
                db.session.add(Role(name=r_name, description=r_desc))
        db.session.commit()

        # Auto-provision admin if defined in environment
        env_admin_user = os.getenv('ADMIN_USERNAME')
        env_admin_pass = os.getenv('ADMIN_PASSWORD')
        env_admin_email = os.getenv('ADMIN_EMAIL', 'admin@quizmaster.local')
        if env_admin_user and env_admin_pass:
            admin_role = Role.query.filter_by(name='admin').first()
            existing_admin = User.query.filter_by(username=env_admin_user).first()
            if not existing_admin and admin_role:
                new_admin = User(
                    username=env_admin_user,
                    email=env_admin_email,
                    full_name="System Administrator",
                    role_id=admin_role.id,
                    is_active=True
                )
                new_admin.set_password(env_admin_pass)
                db.session.add(new_admin)
                db.session.commit()

@app.cli.command("init-db")
def init_db():
    """Initialize database tables and seed baseline roles."""
    bootstrap_defaults()
    click.echo("Database initialized and baseline roles verified.")


@app.cli.command("seed-demo")
def seed_demo_cmd():
    """Idempotently populate realistic demo teachers, students, quizzes, and attempts."""
    from app.services.demo_seeder import seed_demo_data
    with app.app_context():
        bootstrap_defaults()
        stats = seed_demo_data()
        click.echo(f"Demo seed complete: {stats}")


@app.cli.command("reset-demo")
def reset_demo_cmd():
    """Remove only demo accounts and demo quizzes while preserving real user data."""
    from app.services.demo_seeder import reset_demo_data
    with app.app_context():
        removed = reset_demo_data()
        click.echo(f"Demo reset complete: {removed}")

@app.cli.command("create-admin")
@click.option("--username", prompt="Admin username", default="admin", help="Admin username")
@click.option("--email", prompt="Admin email", default="admin@quizmaster.local", help="Admin email")
@click.option("--password", prompt="Admin password", hide_input=True, confirmation_prompt=True, help="Admin password")
@click.option("--fullname", prompt="Admin full name", default="System Administrator", help="Admin full name")
def create_admin_cmd(username, email, password, fullname):
    """Securely provision a platform administrator via CLI."""
    with app.app_context():
        db.create_all()
        admin_role = Role.query.filter_by(name='admin').first()
        if not admin_role:
            admin_role = Role(name='admin', description='Platform administrator')
            db.session.add(admin_role)
            db.session.commit()

        user = User.query.filter_by(username=username).first()
        if user:
            user.email = email
            user.full_name = fullname
            user.role_id = admin_role.id
            user.is_active = True
            user.set_password(password)
            click.echo(f"Updated existing user '{username}' to Administrator.")
        else:
            user = User(
                username=username,
                email=email,
                full_name=fullname,
                role_id=admin_role.id,
                is_active=True
            )
            user.set_password(password)
            db.session.add(user)
            click.echo(f"Provisioned new Administrator '{username}'.")
        db.session.commit()

# Ensure bootstrap runs
bootstrap_defaults()

if __name__ == '__main__':
    # If run with CLI arguments like init-db, create-admin, seed-demo, reset-demo, invoke via Flask CLI
    if len(sys.argv) > 1 and sys.argv[1] in ['init-db', 'create-admin', 'seed-demo', 'reset-demo', '--help']:
        app.cli()
    else:
        port = int(os.getenv('PORT', 5000))
        app.run(host='0.0.0.0', port=port, debug=True)
