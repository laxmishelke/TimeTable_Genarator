from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app import db, login_manager


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # admin, teacher, student
    roll_no = db.Column(db.String(50), unique=True, nullable=True) # Used for students
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)
    college_name = db.Column(db.String(150), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    department = db.relationship('Department', backref='faculty', foreign_keys=[department_id])
    taught_subjects = db.relationship(
        'TeacherSubject', backref='teacher', lazy='dynamic',
        foreign_keys='TeacherSubject.teacher_id'
    )
    availability = db.relationship('TeacherAvailability', backref='teacher', lazy='dynamic')
    group_memberships = db.relationship('StudentGroupMember', backref='student', lazy='dynamic')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.name} ({self.role})>'


class Department(db.Model):
    __tablename__ = 'departments'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    code = db.Column(db.String(10), unique=True, nullable=False)
    shift = db.Column(db.String(20), default='morning') # morning or afternoon

    subjects = db.relationship('Subject', backref='department', lazy='dynamic')
    groups = db.relationship('StudentGroup', backref='department', lazy='dynamic')

    def __repr__(self):
        return f'<Department {self.code}>'


class Room(db.Model):
    __tablename__ = 'rooms'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    room_type = db.Column(db.String(20), nullable=False)  # lecture, lab, seminar

    def __repr__(self):
        return f'<Room {self.name}>'


class Subject(db.Model):
    __tablename__ = 'subjects'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    code = db.Column(db.String(20), unique=True, nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=False)
    lectures_per_week = db.Column(db.Integer, default=3)
    requires_lab      = db.Column(db.Boolean, default=False)
    labs_per_week     = db.Column(db.Integer, default=0)
    lab_duration      = db.Column(db.Integer, default=2) # contiguous hours
    credit_hours      = db.Column(db.Integer, default=3)

    teacher_assignments = db.relationship('TeacherSubject', backref='subject', lazy='dynamic')
    group_assignments = db.relationship('GroupSubject', backref='subject', lazy='dynamic')

    def __repr__(self):
        return f'<Subject {self.code}>'


class TeacherSubject(db.Model):
    __tablename__ = 'teacher_subjects'

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey('subjects.id'), nullable=False)


class TeacherAvailability(db.Model):
    __tablename__ = 'teacher_availability'

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    day = db.Column(db.String(10), nullable=False)
    slot = db.Column(db.Integer, nullable=False)
    is_available = db.Column(db.Boolean, default=True)


class TimeSlot(db.Model):
    __tablename__ = 'time_slots'

    id = db.Column(db.Integer, primary_key=True)
    slot_number = db.Column(db.Integer, nullable=False)
    start_time = db.Column(db.String(10), nullable=False)
    end_time = db.Column(db.String(10), nullable=False)
    label = db.Column(db.String(20), nullable=False)
    shift = db.Column(db.String(20), nullable=True) # morning or afternoon

    @property
    def start_time_12h(self):
        try: return datetime.strptime(self.start_time, "%H:%M").strftime("%I:%M %p")
        except: return self.start_time

    @property
    def end_time_12h(self):
        try: return datetime.strptime(self.end_time, "%H:%M").strftime("%I:%M %p")
        except: return self.end_time

    def __repr__(self):
        return f'<TimeSlot {self.label}>'


class StudentGroup(db.Model):
    __tablename__ = 'student_groups'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    student_count = db.Column(db.Integer, nullable=False)

    subjects = db.relationship('GroupSubject', backref='group', lazy='dynamic')
    members = db.relationship('StudentGroupMember', backref='group', lazy='dynamic')

    def __repr__(self):
        return f'<StudentGroup {self.name}>'


class GroupSubject(db.Model):
    __tablename__ = 'group_subjects'

    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('student_groups.id'), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey('subjects.id'), nullable=False)

    subject_rel = db.relationship('Subject', overlaps="group_assignments,subject")


class StudentGroupMember(db.Model):
    __tablename__ = 'student_group_members'

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('student_groups.id'), nullable=False)


class Timetable(db.Model):
    __tablename__ = 'timetables'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    generated_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=False)
    status = db.Column(db.String(20), default='draft')  # draft, active, archived

    entries = db.relationship('TimetableEntry', backref='timetable', lazy='dynamic', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<Timetable {self.name}>'


class TimetableEntry(db.Model):
    __tablename__ = 'timetable_entries'

    id = db.Column(db.Integer, primary_key=True)
    timetable_id = db.Column(db.Integer, db.ForeignKey('timetables.id'), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey('subjects.id'), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('student_groups.id'), nullable=False)
    day = db.Column(db.String(10), nullable=False)
    slot_id = db.Column(db.Integer, db.ForeignKey('time_slots.id'), nullable=False)
    type = db.Column(db.String(50), default='lecture') # lecture, lab, lab_Batch A, etc.

    subject = db.relationship('Subject')
    teacher = db.relationship('User')
    room = db.relationship('Room')
    group = db.relationship('StudentGroup')
    slot = db.relationship('TimeSlot')

    def __repr__(self):
        return f'<TimetableEntry {self.day} slot {self.slot_id}>'
