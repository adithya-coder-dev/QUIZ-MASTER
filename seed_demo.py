import argparse
from app import create_app
from app.models import db, ensure_schema_columns
from app.services.demo_seeder import (
    seed_demo_data, reset_demo_data,
    DEMO_ADMIN_PASSWORD, DEMO_TEACHER_PASSWORD, DEMO_STUDENT_PASSWORD
)

app = create_app()


def main():
    parser = argparse.ArgumentParser(description='Quiz Master Demo Database Seeder')
    parser.add_argument('--reset', action='store_true', help='Remove only demo accounts and demo quizzes (preserves real user data)')
    args = parser.parse_args()

    with app.app_context():
        db.create_all()
        ensure_schema_columns()

        if args.reset:
            removed = reset_demo_data()
            print(f"Demo data reset complete: removed {removed['users_removed']} demo users and {removed['quizzes_removed']} demo quizzes.")
            print("All real user accounts and admin accounts were preserved.")
        else:
            stats = seed_demo_data()
            print("Demo data seeding complete (idempotent):")
            print(f"  Admins created        : {stats['admins_created']}")
            print(f"  Teachers created      : {stats['teachers_created']}")
            print(f"  Students created      : {stats['students_created']}")
            print(f"  Question Banks created: {stats['question_banks_created']}")
            print(f"  Quizzes created       : {stats['quizzes_created']}")
            print(f"  Questions created     : {stats['questions_created']}")
            print(f"  Attempts created      : {stats['attempts_created']}")
            print("\nDemo Login Credentials (Demonstration Accounts Only):")
            print(f"  Admin    : demo_admin                        | Password: {DEMO_ADMIN_PASSWORD}")
            print(f"  Teachers : demo_teacher_1 .. demo_teacher_5  | Password: {DEMO_TEACHER_PASSWORD}")
            print(f"  Students : demo_student_01 .. demo_student_30 | Password: {DEMO_STUDENT_PASSWORD}")


if __name__ == '__main__':
    main()
