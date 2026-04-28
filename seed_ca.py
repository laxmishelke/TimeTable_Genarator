from app import create_app, db
from app.models import Department, Subject, User, TeacherSubject, StudentGroup, GroupSubject
from werkzeug.security import generate_password_hash

def seed_ca():
    app = create_app()
    with app.app_context():
        print("[CA] Seeding records...")
        
        # 1. Department
        dept_ca = Department.query.filter_by(code='CA').first()
        if not dept_ca:
            dept_ca = Department(name='Computer Applications', code='CA', shift='morning')
            db.session.add(dept_ca)
            db.session.flush()
            print(f" - Created Department: {dept_ca.name}")
        
        # 2. Subjects
        subjects_data = [
            # code, name, lectures, requires_lab, labs_per_week, credits
            ('CA101', 'C Programming', 4, True, 2, 4),
            ('CA102', 'Business Communication', 4, False, 0, 4),
            ('CA103', 'Statistics', 4, False, 0, 4),
            ('CA104', 'DBMS', 4, True, 2, 4),
        ]
        
        subjects = {}
        for code, name, lec, lab, lab_wk, crd in subjects_data:
            s = Subject.query.filter_by(code=code).first()
            if not s:
                s = Subject(
                    code=code, name=name, 
                    department_id=dept_ca.id,
                    lectures_per_week=lec,
                    requires_lab=lab,
                    labs_per_week=lab_wk,
                    lab_duration=3, # Standard 3-hour lab
                    credit_hours=crd
                )
                db.session.add(s)
            else:
                # Update existing for development/testing
                s.name = name
                s.lectures_per_week = lec
                s.requires_lab = lab
                s.labs_per_week = lab_wk
            subjects[code] = s
        db.session.flush()
        print(" - Subjects registered.")

        # 3. Teachers
        teachers_data = [
            ('sunil@edu.in',  'Dr. Sunil Sharma',    'CA101'),
            ('sai@edu.in',    'Prof. Sai Deshmukh', 'CA102'),
            ('vivek@edu.in',  'Dr. Vivek Dak',       'CA103'),
            ('janhvi@edu.in', 'Prof. Janvhi Patil',  'CA104'),
        ]
        
        pass_hash = generate_password_hash('Teacher@123')
        for email, name, s_code in teachers_data:
            u = User.query.filter_by(email=email).first()
            if not u:
                u = User(
                    email=email,
                    password_hash=pass_hash,
                    role='teacher',
                    name=name,
                    department_id=dept_ca.id
                )
                db.session.add(u)
                db.session.flush()
            
            # Link to subject
            subj = subjects[s_code]
            link = TeacherSubject.query.filter_by(teacher_id=u.id, subject_id=subj.id).first()
            if not link:
                db.session.add(TeacherSubject(teacher_id=u.id, subject_id=subj.id))
        
        print(" - Faculty registered and assigned.")

        # 4. Student Group & Enrollment (To make it functional)
        group = StudentGroup.query.filter_by(name='FY CA').first()
        if not group:
            group = StudentGroup(name='FY CA', department_id=dept_ca.id, year=1, student_count=60)
            db.session.add(group)
            db.session.flush()
            
            # Enroll all subjects
            for s in subjects.values():
                db.session.add(GroupSubject(group_id=group.id, subject_id=s.id))
            print(" - Student Group 'FY CA' created and enrolled.")

        db.session.commit()
        print("[OK] CA Records Integrated successfully.")

if __name__ == "__main__":
    seed_ca()
