"""
init_db.py — Creates all tables and seeds sample data.
Run ONCE before starting the app:   python init_db.py
"""

from app import create_app, db
from app.models import (
    User, Department, Room, Subject, TeacherSubject,
    TeacherAvailability, TimeSlot, StudentGroup, GroupSubject,
    StudentGroupMember, Timetable
)

DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

app = create_app()

with app.app_context():
    print("[DB] Dropping existing tables...")
    db.drop_all()
    print("[DB] Creating tables...")
    db.create_all()

    # ──────────────────────────────────────────────────────────────────
    # Admin
    # ──────────────────────────────────────────────────────────────────
    admin = User(name='Admin', email='admin@college.edu', role='admin')
    admin.set_password('Admin@123')
    db.session.add(admin)

    # ──────────────────────────────────────────────────────────────────
    # Departments
    # ──────────────────────────────────────────────────────────────────
    dept_cs  = Department(name='Computer Science',   code='CS',  shift='morning')
    dept_ece = Department(name='Electronics & Comm', code='ECE', shift='afternoon')
    dept_me  = Department(name='Mechanical Engg',    code='ME',  shift='morning')
    dept_ma  = Department(name='Mathematics',         code='MA',  shift='morning')
    db.session.add_all([dept_cs, dept_ece, dept_me, dept_ma])
    db.session.flush()

    # ──────────────────────────────────────────────────────────────────
    # Rooms
    # ──────────────────────────────────────────────────────────────────
    room_list = [
        ('101', 80, 'lecture'), ('102', 80, 'lecture'), ('103', 80, 'lecture'),
        ('105', 60, 'lecture'), ('106', 80, 'lecture'), ('110', 80, 'lecture'),
        ('109', 90, 'lecture'), ('114', 80, 'lab'),     ('115', 80, 'lab'),
        ('117', 40, 'lab'),     ('118', 40, 'lab'),     ('119', 50, 'lab'),
    ]
    rooms = [Room(name=n, capacity=c, room_type=t) for n, c, t in room_list]
    db.session.add_all(rooms)
    db.session.flush()

    # ──────────────────────────────────────────────────────────────────
    # Time Slots (Morning 8-12:30, Afternoon 1-4:30)
    # ──────────────────────────────────────────────────────────────────
    slot_data = [
        # Morning Shift (1-4)
        (1, '08:00', '09:00', '08:00–09:00', 'morning'),
        (2, '09:00', '10:00', '09:00–10:00', 'morning'),
        (3, '10:15', '11:15', '10:15–11:15', 'morning'),
        (4, '11:15', '12:15', '11:15–12:15', 'morning'),
        # Afternoon Shift (5-7)
        (5, '13:00', '14:00', '13:00–14:00', 'afternoon'),
        (6, '14:00', '15:00', '14:00–15:00', 'afternoon'),
        (7, '15:15', '16:15', '15:15–16:15', 'afternoon'),
    ]
    slots = []
    for num, start, end, label, shft in slot_data:
        s = TimeSlot(slot_number=num, start_time=start, end_time=end, label=label, shift=shft)
        db.session.add(s)
        slots.append(s)
    db.session.flush()

    # ──────────────────────────────────────────────────────────────────
    # Subjects
    # ──────────────────────────────────────────────────────────────────
    subjects = {
        'DS':   Subject(name='Data Structures',        code='CS301', department_id=dept_cs.id,  lectures_per_week=3, requires_lab=False, credit_hours=4),
        'OS':   Subject(name='Operating Systems',      code='CS302', department_id=dept_cs.id,  lectures_per_week=3, requires_lab=False, credit_hours=4),
        'DB':   Subject(name='Database Systems',       code='CS303', department_id=dept_cs.id,  lectures_per_week=2, requires_lab=True,  credit_hours=4),
        'CN':   Subject(name='Computer Networks',      code='CS304', department_id=dept_cs.id,  lectures_per_week=3, requires_lab=False, credit_hours=3),
        'DL':   Subject(name='Digital Logic',          code='ECE301',department_id=dept_ece.id, lectures_per_week=3, requires_lab=False, credit_hours=3),
        'SE':   Subject(name='Signals & Systems',      code='ECE302',department_id=dept_ece.id, lectures_per_week=3, requires_lab=False, credit_hours=3),
        'EM':   Subject(name='Electromagnetics',       code='ECE303',department_id=dept_ece.id, lectures_per_week=2, requires_lab=False, credit_hours=3),
        'TD':   Subject(name='Thermodynamics',         code='ME301', department_id=dept_me.id,  lectures_per_week=3, requires_lab=False, credit_hours=4),
        'FM':   Subject(name='Fluid Mechanics',        code='ME302', department_id=dept_me.id,  lectures_per_week=2, requires_lab=False, credit_hours=3),
        'CA':   Subject(name='Complex Analysis',       code='MA301', department_id=dept_ma.id,  lectures_per_week=3, requires_lab=False, credit_hours=3),
        'LA':   Subject(name='Linear Algebra',         code='MA302', department_id=dept_ma.id,  lectures_per_week=3, requires_lab=False, credit_hours=3),
    }
    for s in subjects.values():
        db.session.add(s)
    db.session.flush()

    # ──────────────────────────────────────────────────────────────────
    # Teachers
    # ──────────────────────────────────────────────────────────────────
    teacher_data = [
        ('Dr. Rajiv Sharma',   'dr.sharma@college.edu',   ['DS', 'OS'],        dept_cs.id),
        ('Prof. Meera Nair',   'prof.nair@college.edu',   ['DB', 'CN'],        dept_cs.id),
        ('Dr. Anil Gupta',     'dr.gupta@college.edu',    ['DL', 'SE', 'EM'],  dept_ece.id),
        ('Prof. Sunita Verma', 'prof.verma@college.edu',  ['TD', 'FM'],        dept_me.id),
        ('Dr. Kavita Rao',     'dr.rao@college.edu',      ['CA', 'LA'],        dept_ma.id),
        ('Prof. Suresh Kumar', 'prof.kumar@college.edu',  ['DS', 'DB', 'CN'],  dept_cs.id),
    ]
    teachers = []
    for name, email, subj_codes, d_id in teacher_data:
        t = User(name=name, email=email, role='teacher', department_id=d_id)
        t.set_password('Teacher@123')
        db.session.add(t)
        db.session.flush()
        teachers.append(t)
        for code in subj_codes:
            db.session.add(TeacherSubject(teacher_id=t.id, subject_id=subjects[code].id))
        teachers.append(t)

    db.session.flush()

    # All teachers are available on all slots by default

    # ──────────────────────────────────────────────────────────────────
    # Students
    # ──────────────────────────────────────────────────────────────────
    student_names = [
        ('Alice Johnson',   'alice@college.edu'),
        ('Bob Singh',       'bob@college.edu'),
        ('Carol Patel',     'carol@college.edu'),
        ('David Mehta',     'david@college.edu'),
        ('Eva Thomas',      'eva@college.edu'),
        ('Frank Reddy',     'frank@college.edu'),
        ('Grace Kim',       'grace@college.edu'),
        ('Henry Kapoor',    'henry@college.edu'),
        ('Irene Prasad',    'irene@college.edu'),
        ('Jack Mishra',     'jack@college.edu'),
        ('Karen Das',       'karen@college.edu'),
        ('Leo Choudhary',   'leo@college.edu'),
    ]
    students = []
    for name, email in student_names:
        s = User(name=name, email=email, role='student')
        s.set_password('Student@123')
        db.session.add(s)
        students.append(s)
    db.session.flush()

    # ──────────────────────────────────────────────────────────────────
    # Student Groups
    # ──────────────────────────────────────────────────────────────────
    grp_cs1  = StudentGroup(name='CS Year 1 – A', department_id=dept_cs.id,  year=1, student_count=30)
    grp_cs2  = StudentGroup(name='CS Year 2 – B', department_id=dept_cs.id,  year=2, student_count=28)
    grp_ece1 = StudentGroup(name='ECE Year 1 – A',department_id=dept_ece.id, year=1, student_count=32)
    grp_me1  = StudentGroup(name='ME Year 1 – A', department_id=dept_me.id,  year=1, student_count=25)
    db.session.add_all([grp_cs1, grp_cs2, grp_ece1, grp_me1])
    db.session.flush()

    # Assign subjects to groups
    group_subjects = {
        grp_cs1.id:  ['DS', 'OS', 'CA'],
        grp_cs2.id:  ['DB', 'CN', 'LA'],
        grp_ece1.id: ['DL', 'SE', 'EM'],
        grp_me1.id:  ['TD', 'FM', 'CA'],
    }
    for gid, codes in group_subjects.items():
        for code in codes:
            db.session.add(GroupSubject(group_id=gid, subject_id=subjects[code].id))

    # Assign students to groups (3 per group)
    assignments = [
        (students[0],  grp_cs1),
        (students[1],  grp_cs1),
        (students[2],  grp_cs1),
        (students[3],  grp_cs2),
        (students[4],  grp_cs2),
        (students[5],  grp_cs2),
        (students[6],  grp_ece1),
        (students[7],  grp_ece1),
        (students[8],  grp_ece1),
        (students[9],  grp_me1),
        (students[10], grp_me1),
        (students[11], grp_me1),
    ]
    for student, group in assignments:
        db.session.add(StudentGroupMember(student_id=student.id, group_id=group.id))

    db.session.commit()


    print("\n[OK] Database initialized successfully!\n")
    print("=" * 50)
    print("  Demo Credentials")
    print("=" * 50)
    print("  Admin:   admin@college.edu        / Admin@123")
    print("  Teacher: dr.sharma@college.edu    / Teacher@123")
    print("  Teacher: prof.nair@college.edu    / Teacher@123")
    print("  Teacher: dr.gupta@college.edu     / Teacher@123")
    print("  Student: alice@college.edu        / Student@123")
    print("  Student: frank@college.edu        / Student@123")
    print("=" * 50)
    print("\nRun:  python run.py")
    print("Open: http://localhost:5000/auth/login\n")
