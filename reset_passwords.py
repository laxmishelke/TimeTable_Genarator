from app import create_app, db
from app.models import User

app = create_app()
with app.app_context():
    students = User.query.filter_by(role='student').all()
    for s in students:
        s.set_password('STUDENT')
    
    teachers = User.query.filter_by(role='teacher').all()
    for t in teachers:
        t.set_password('TEACHER')
    
    db.session.commit()
    print(f"Updated {len(students)} student(s) and {len(teachers)} teacher(s) passwords.")
