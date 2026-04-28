from flask import render_template, redirect, url_for, flash, request, jsonify, abort
from flask_login import login_required, current_user
from app.admin import admin_bp
from app.models import (
    User, Department, Room, Subject, TeacherSubject,
    TeacherAvailability, TimeSlot, StudentGroup, GroupSubject,
    StudentGroupMember, Timetable, TimetableEntry
)
from app import db
from app.scheduler.engine import TimetableEngine, DAYS, preflight_check
from app.scheduler.constraints import validate_timetable
from datetime import datetime
import json


def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            abort(403)
        return f(*args, **kwargs)
    return decorated


# ──────────────────────────────────────────────────────────────────────
# Class lookup API  (used by the wizard AJAX call)
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/class/check')
@login_required
@admin_required
def class_check():
    name = request.args.get('name', '').strip()
    if not name:
        return jsonify(found=False)

    group = StudentGroup.query.filter(
        db.func.lower(StudentGroup.name) == name.lower()
    ).first()

    if not group:
        return jsonify(found=False)

    dept = Department.query.get(group.department_id)

    # Gather subjects + each subject's first assigned teacher
    subjects_data = []
    for gs in GroupSubject.query.filter_by(group_id=group.id).all():
        subj = Subject.query.get(gs.subject_id)
        if not subj:
            continue
        ts = TeacherSubject.query.filter_by(subject_id=subj.id).first()
        teacher = User.query.get(ts.teacher_id) if ts else None
        subjects_data.append({
            'id':          subj.id,
            'name':        subj.name,
            'code':        subj.code,
            'lpw':         subj.lectures_per_week,
            'lab':         subj.requires_lab,
            'credits':     subj.credit_hours,
            'teacher_id':  teacher.id   if teacher else None,
            'teacher_name':teacher.name if teacher else '',
        })

    return jsonify(
        found=True,
        group={
            'id':            group.id,
            'name':          group.name,
            'dept_id':       group.department_id,
            'dept_name':     dept.name if dept else '',
            'year':          group.year,
            'student_count': group.student_count,
        },
        subjects=subjects_data
    )


# ──────────────────────────────────────────────────────────────────────
# Dashboard
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/dashboard')
@login_required
@admin_required
def dashboard():
    stats = {
        'rooms':      Room.query.count(),
        'subjects':   Subject.query.count(),
        'teachers':   User.query.filter_by(role='teacher').count(),
        'students':   User.query.filter_by(role='student').count(),
        'groups':     StudentGroup.query.count(),
        'timetables': Timetable.query.count(),
    }
    active_tt = Timetable.query.filter_by(is_active=True).first()
    recent_tt = Timetable.query.order_by(Timetable.generated_at.desc()).limit(5).all()
    return render_template('admin/dashboard.html',
                           stats=stats,
                           active_tt=active_tt,
                           recent_tt=recent_tt)


# ──────────────────────────────────────────────────────────────────────
# Departments
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/departments')
@login_required
@admin_required
def departments():
    depts = Department.query.order_by(Department.name).all()
    return render_template('admin/departments.html', departments=depts)


@admin_bp.route('/departments/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_department():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        code = request.form.get('code', '').strip().upper()
        shift = request.form.get('shift', 'morning')
        if not name or not code:
            flash('Name and code are required.', 'danger')
        elif Department.query.filter_by(code=code).first():
            flash(f'Department code "{code}" already exists.', 'danger')
        else:
            db.session.add(Department(name=name, code=code, shift=shift))
            db.session.commit()
            flash(f'Department "{name}" added.', 'success')
            return redirect(url_for('admin.departments'))
    return render_template('admin/add_department.html')


@admin_bp.route('/departments/edit/<int:dept_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_department(dept_id):
    dept = Department.query.get_or_404(dept_id)
    if request.method == 'POST':
        dept.name = request.form.get('name', '').strip()
        dept.code = request.form.get('code', '').strip().upper()
        dept.shift = request.form.get('shift', 'morning')
        db.session.commit()
        flash(f'Department "{dept.name}" updated.', 'success')
        return redirect(url_for('admin.departments'))
    return render_template('admin/edit_department.html', department=dept)


@admin_bp.route('/departments/delete/<int:dept_id>', methods=['POST'])
@login_required
@admin_required
def delete_department(dept_id):
    dept = Department.query.get_or_404(dept_id)
    # Check if any Subjects or Groups are linked
    if dept.subjects.count() > 0 or dept.groups.count() > 0:
        flash(f'Cannot delete "{dept.name}". It is associated with active subjects or classes.', 'danger')
        return redirect(url_for('admin.departments'))
    db.session.delete(dept)
    db.session.commit()
    flash(f'Department "{dept.name}" deleted.', 'info')
    return redirect(url_for('admin.departments'))


# ──────────────────────────────────────────────────────────────────────
# Rooms
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/rooms')
@login_required
@admin_required
def rooms():
    rooms = Room.query.all()
    return render_template('admin/rooms.html', rooms=rooms)


@admin_bp.route('/rooms/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_room():
    if request.method == 'POST':
        name      = request.form.get('name', '').strip()
        capacity  = request.form.get('capacity', 0, type=int)
        room_type = request.form.get('room_type', 'lecture')
        if not name or capacity <= 0:
            flash('Room name and capacity are required.', 'danger')
        else:
            db.session.add(Room(name=name, capacity=capacity, room_type=room_type))
            db.session.commit()
            flash(f'Room "{name}" added.', 'success')
            return redirect(url_for('admin.rooms'))
    return render_template('admin/add_room.html')


@admin_bp.route('/rooms/edit/<int:room_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_room(room_id):
    room = Room.query.get_or_404(room_id)
    if request.method == 'POST':
        room.name      = request.form.get('name', '').strip()
        room.capacity  = request.form.get('capacity', type=int)
        room.room_type = request.form.get('room_type')
        db.session.commit()
        flash(f'Room "{room.name}" updated.', 'success')
        return redirect(url_for('admin.rooms'))
    return render_template('admin/edit_room.html', room=room)


@admin_bp.route('/rooms/delete/<int:room_id>', methods=['POST'])
@login_required
@admin_required
def delete_room(room_id):
    room = Room.query.get_or_404(room_id)
    db.session.delete(room)
    db.session.commit()
    flash(f'Room "{room.name}" deleted.', 'info')
    return redirect(url_for('admin.rooms'))


# ──────────────────────────────────────────────────────────────────────
# Subjects
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/subjects')
@login_required
@admin_required
def subjects():
    all_subjects = Subject.query.all()
    # Sort subjects by the name of their first assigned group, fallback to "ZZZ" if unassigned
    subjects = sorted(all_subjects, key=lambda s: s.group_assignments.first().group.name if s.group_assignments.first() else "ZZZ")
    departments = Department.query.all()
    return render_template('admin/subjects.html', subjects=subjects, departments=departments)


@admin_bp.route('/subjects/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_subject():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        code = request.form.get('code', '').strip().upper()
        dept_id = request.form.get('department_id', type=int)
        group_id = request.form.get('group_id', type=int)
        requires_lab = 'requires_lab' in request.form
        lpw = 0 if requires_lab else request.form.get('lectures_per_week', 3, type=int)
        lab_pw = request.form.get('labs_per_week', 0, type=int)
        lab_dur = request.form.get('lab_duration', 2, type=int)
        credits = request.form.get('credit_hours', 3, type=int)

        if not name or not code or not dept_id or not group_id:
            flash('Please fill in all required fields.', 'danger')
            return redirect(url_for('admin.add_subject'))

        # Check for existing subject by code
        subj = Subject.query.filter_by(code=code).first()
        if not subj:
            subj = Subject(
                name=name, code=code, department_id=dept_id,
                lectures_per_week=lpw,
                requires_lab=requires_lab,
                labs_per_week=lab_pw if requires_lab else 0,
                lab_duration=lab_dur if requires_lab else 0,
                credit_hours=credits
            )
            db.session.add(subj)
            db.session.flush()
        else:
            # Optionally update existing subject if needed, but here we just link
            flash(f'Subject "{code}" already exists in the catalog. Linking to the selected class.', 'info')

        # Link to group if not already linked
        link = GroupSubject.query.filter_by(group_id=group_id, subject_id=subj.id).first()
        if not link:
            db.session.add(GroupSubject(group_id=group_id, subject_id=subj.id))
            db.session.commit()
            flash(f'Subject "{name}" successfully enrolled for the class.', 'success')
        else:
            flash(f'Subject "{name}" is already assigned to this class.', 'warning')
            
        return redirect(url_for('admin.subjects'))

    departments = Department.query.all()
    groups = StudentGroup.query.all()
    return render_template('admin/add_subject.html', departments=departments, groups=groups)


@admin_bp.route('/subjects/edit/<int:subject_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_subject(subject_id):
    subj = Subject.query.get_or_404(subject_id)
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        code = request.form.get('code', '').strip().upper()
        
        # Check for unique code conflict (excluding current subject)
        existing = Subject.query.filter(Subject.code == code, Subject.id != subj.id).first()
        if existing:
            flash(f'Error: Subject code "{code}" is already in use by another subject.', 'danger')
            return redirect(url_for('admin.edit_subject', subject_id=subj.id))

        subj.name = name
        subj.code = code
        subj.department_id = request.form.get('department_id', type=int)
        
        # Class (Group) update
        new_group_id = request.form.get('group_id', type=int)
        if new_group_id:
            # Simple sync: remove all old and add the new one
            from app.models import GroupSubject
            GroupSubject.query.filter_by(subject_id=subj.id).delete()
            gs = GroupSubject(group_id=new_group_id, subject_id=subj.id)
            db.session.add(gs)

        subj.requires_lab = 'requires_lab' in request.form
        subj.lectures_per_week = 0 if subj.requires_lab else request.form.get('lectures_per_week', 3, type=int)
        
        subj.labs_per_week = request.form.get('labs_per_week', 0, type=int) if subj.requires_lab else 0
        subj.lab_duration = request.form.get('lab_duration', 0, type=int) if subj.requires_lab else 0
        subj.credit_hours = request.form.get('credit_hours', type=int)
        
        db.session.commit()
        
        flash(f'Subject "{subj.name}" updated.', 'success')
        return redirect(url_for('admin.subjects'))
    
    from app.models import StudentGroup
    departments = Department.query.all()
    groups = StudentGroup.query.all()
    # Get current group ID for this subject (assuming one for UI)
    current_gs = subj.group_assignments.first()
    current_group_id = current_gs.group_id if current_gs else None

    return render_template('admin/edit_subject.html', 
                           subject=subj, 
                           departments=departments, 
                           groups=groups,
                           current_group_id=current_group_id)


@admin_bp.route('/subjects/delete/<int:subject_id>', methods=['POST'])
@login_required
@admin_required
def delete_subject(subject_id):
    subj = Subject.query.get_or_404(subject_id)
    db.session.delete(subj)
    db.session.commit()
    flash(f'Subject "{subj.name}" deleted.', 'info')
    return redirect(url_for('admin.subjects'))


# ──────────────────────────────────────────────────────────────────────
# Teachers
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/teachers')
@login_required
@admin_required
def teachers():
    teachers  = User.query.filter_by(role='teacher').all()
    subjects  = Subject.query.all()
    ts_map    = {}
    for ts in TeacherSubject.query.all():
        ts_map.setdefault(ts.teacher_id, []).append(ts.subject_id)
    return render_template('admin/teachers.html', teachers=teachers, subjects=subjects, ts_map=ts_map)


@admin_bp.route('/teachers/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_teacher():
    if request.method == 'POST':
        name     = request.form.get('name', '').strip()
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        dept_id  = request.form.get('department_id', type=int)
        subj_ids = request.form.getlist('subject_ids', type=int)

        if not name or not email or not password:
            flash('Name, email, and password are required.', 'danger')
        elif User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
        else:
            t = User(name=name, email=email, role='teacher', department_id=dept_id)
            t.set_password(password)
            db.session.add(t)
            db.session.flush()
            for sid in subj_ids:
                db.session.add(TeacherSubject(teacher_id=t.id, subject_id=sid))
            db.session.commit()
            flash(f'Teacher "{name}" added.', 'success')
            return redirect(url_for('admin.teachers'))
    subjects = Subject.query.all()
    departments = Department.query.all()
    return render_template('admin/add_teacher.html', subjects=subjects, departments=departments)


@admin_bp.route('/teachers/edit/<int:teacher_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_teacher(teacher_id):
    t = User.query.get_or_404(teacher_id)
    if request.method == 'POST':
        t.name  = request.form.get('name', '').strip()
        t.email = request.form.get('email', '').strip()
        t.department_id = request.form.get('department_id', type=int)
        
        if request.form.get('password'):
            t.set_password(request.form.get('password'))
        
        # Update subjects (Replace existing)
        TeacherSubject.query.filter_by(teacher_id=t.id).delete()
        subj_ids = request.form.getlist('subject_ids', type=int)
        for sid in subj_ids:
            db.session.add(TeacherSubject(teacher_id=t.id, subject_id=sid))
        
        db.session.commit()
        flash(f'Teacher "{t.name}" updated.', 'success')
        return redirect(url_for('admin.teachers'))
    
    subjects = Subject.query.all()
    departments = Department.query.all()
    assigned_ids = [ts.subject_id for ts in TeacherSubject.query.filter_by(teacher_id=t.id).all()]
    return render_template('admin/edit_teacher.html', 
                           teacher=t, subjects=subjects, 
                           departments=departments,
                           assigned_ids=assigned_ids)


@admin_bp.route('/teachers/delete/<int:teacher_id>', methods=['POST'])
@login_required
@admin_required
def delete_teacher(teacher_id):
    t = User.query.get_or_404(teacher_id)
    db.session.delete(t)
    db.session.commit()
    flash(f'Teacher "{t.name}" deleted.', 'info')
    return redirect(url_for('admin.teachers'))


# ──────────────────────────────────────────────────────────────────────
# Student Groups
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/groups')
@login_required
@admin_required
def groups():
    groups      = StudentGroup.query.all()
    departments = Department.query.all()
    subjects    = Subject.query.all()
    students    = User.query.filter_by(role='student').all()
    gs_map      = {}
    for gs in GroupSubject.query.all():
        gs_map.setdefault(gs.group_id, []).append(gs.subject_id)
    mem_map = {}
    for m in StudentGroupMember.query.all():
        mem_map.setdefault(m.group_id, []).append(m.student_id)
    return render_template('admin/groups.html',
                           groups=groups, departments=departments,
                           subjects=subjects, students=students,
                           gs_map=gs_map, mem_map=mem_map)


@admin_bp.route('/groups/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_group():
    if request.method == 'POST':
        name       = request.form.get('name', '').strip()
        dept_id    = request.form.get('department_id', type=int)
        year       = request.form.get('year', 1, type=int)
        count      = request.form.get('student_count', 30, type=int)
        subj_ids   = request.form.getlist('subject_ids', type=int)

        if not name or not dept_id:
            flash('Name and department are required.', 'danger')
        else:
            g = StudentGroup(name=name, department_id=dept_id, year=year, student_count=count)
            db.session.add(g)
            db.session.flush()
            for sid in subj_ids:
                db.session.add(GroupSubject(group_id=g.id, subject_id=sid))
            db.session.commit()
            flash(f'Group "{name}" added.', 'success')
            return redirect(url_for('admin.groups'))
    departments = Department.query.all()
    subjects = Subject.query.all()
    return render_template('admin/add_group.html', departments=departments, subjects=subjects)


@admin_bp.route('/groups/edit/<int:group_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_group(group_id):
    g = StudentGroup.query.get_or_404(group_id)
    if request.method == 'POST':
        g.name = request.form.get('name', '').strip()
        g.department_id = request.form.get('department_id', type=int)
        g.year = request.form.get('year', type=int)
        g.student_count = request.form.get('student_count', type=int)
        
        # Update subjects
        GroupSubject.query.filter_by(group_id=g.id).delete()
        subj_ids = request.form.getlist('subject_ids', type=int)
        for sid in subj_ids:
            db.session.add(GroupSubject(group_id=g.id, subject_id=sid))
            
        db.session.commit()
        flash(f'Group "{g.name}" updated.', 'success')
        return redirect(url_for('admin.groups'))
    
    departments = Department.query.all()
    subjects = Subject.query.all()
    assigned_ids = [gs.subject_id for gs in GroupSubject.query.filter_by(group_id=g.id).all()]
    return render_template('admin/edit_group.html', group=g, departments=departments, subjects=subjects, assigned_ids=assigned_ids)


@admin_bp.route('/groups/delete/<int:group_id>', methods=['POST'])
@login_required
@admin_required
def delete_group(group_id):
    g = StudentGroup.query.get_or_404(group_id)
    db.session.delete(g)
    db.session.commit()
    flash(f'Group "{g.name}" deleted.', 'info')
    return redirect(url_for('admin.groups'))


# ──────────────────────────────────────────────────────────────────────
# Students
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/students')
@login_required
@admin_required
def students():
    students = User.query.filter_by(role='student').all()
    groups   = StudentGroup.query.all()
    mem_map  = {}
    for m in StudentGroupMember.query.all():
        mem_map[m.student_id] = m.group_id
    return render_template('admin/students.html', students=students, groups=groups, mem_map=mem_map)


@admin_bp.route('/students/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_student():
    if request.method == 'POST':
        name     = request.form.get('name', '').strip()
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        roll_no  = request.form.get('roll_no', '').strip() or None
        group_id = request.form.get('group_id', type=int)

        if not name or not email or not password:
            flash('Name, email, and password are required.', 'danger')
        elif User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
        elif roll_no and User.query.filter_by(roll_no=roll_no).first():
            flash('Roll number already in use.', 'danger')
        else:
            s = User(name=name, email=email, role='student', roll_no=roll_no)
            s.set_password(password)
            db.session.add(s)
            db.session.flush()
            if group_id:
                db.session.add(StudentGroupMember(student_id=s.id, group_id=group_id))
            db.session.commit()
            flash(f'Student "{name}" added.', 'success')
            return redirect(url_for('admin.students'))
    groups = StudentGroup.query.all()
    return render_template('admin/add_student.html', groups=groups)


@admin_bp.route('/students/edit/<int:student_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_student(student_id):
    s = User.query.get_or_404(student_id)
    if request.method == 'POST':
        s.name = request.form.get('name', '').strip()
        s.email = request.form.get('email', '').strip()
        
        roll_no = request.form.get('roll_no', '').strip() or None
        # Check uniqueness ignoring self
        if roll_no and User.query.filter(User.roll_no == roll_no, User.id != s.id).first():
            flash('Roll number already in use.', 'danger')
            return redirect(url_for('admin.edit_student', student_id=s.id))
        s.roll_no = roll_no

        if request.form.get('password'):
            s.set_password(request.form.get('password'))
            
        # Update group (Replace existing)
        StudentGroupMember.query.filter_by(student_id=s.id).delete()
        group_id = request.form.get('group_id', type=int)
        if group_id:
            db.session.add(StudentGroupMember(student_id=s.id, group_id=group_id))
            
        db.session.commit()
        flash(f'Student "{s.name}" updated.', 'success')
        return redirect(url_for('admin.students'))
        
    groups = StudentGroup.query.all()
    membership = StudentGroupMember.query.filter_by(student_id=s.id).first()
    assigned_group_id = membership.group_id if membership else None
    return render_template('admin/edit_student.html', student=s, groups=groups, assigned_group_id=assigned_group_id)


@admin_bp.route('/students/delete/<int:student_id>', methods=['POST'])
@login_required
@admin_required
def delete_student(student_id):
    s = User.query.get_or_404(student_id)
    db.session.delete(s)
    db.session.commit()
    flash(f'Student "{s.name}" deleted.', 'info')
    return redirect(url_for('admin.students'))


# ──────────────────────────────────────────────────────────────────────
# Time Slots
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/timeslots')
@login_required
@admin_required
def timeslots():
    slots = TimeSlot.query.order_by(TimeSlot.slot_number).all()
    return render_template('admin/timeslots.html', slots=slots)


@admin_bp.route('/timeslots/add', methods=['POST'])
@login_required
@admin_required
def add_timeslot():
    slot_num = request.form.get('slot_number', type=int)
    start    = request.form.get('start_time', '').strip()
    end      = request.form.get('end_time', '').strip()
    label    = request.form.get('label', '').strip()
    if not slot_num or not start or not end or not label:
        flash('All fields required.', 'danger')
    else:
        db.session.add(TimeSlot(slot_number=slot_num, start_time=start, end_time=end, label=label))
        db.session.commit()
        flash('Time slot added.', 'success')
    return redirect(url_for('admin.timeslots'))


@admin_bp.route('/timeslots/delete/<int:slot_id>', methods=['POST'])
@login_required
@admin_required
def delete_timeslot(slot_id):
    slot = TimeSlot.query.get_or_404(slot_id)
    db.session.delete(slot)
    db.session.commit()
    flash('Time slot deleted.', 'info')
    return redirect(url_for('admin.timeslots'))


# ──────────────────────────────────────────────────────────────────────
# Teacher Availability
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/availability')
@login_required
@admin_required
def availability():
    teachers = User.query.filter_by(role='teacher').all()
    slots    = TimeSlot.query.order_by(TimeSlot.slot_number).all()
    avail_data = {}
    for av in TeacherAvailability.query.all():
        avail_data[(av.teacher_id, av.day, av.slot)] = av.is_available
    return render_template('admin/availability.html',
                           teachers=teachers, slots=slots,
                           days=DAYS, avail_data=avail_data)


@admin_bp.route('/availability/update', methods=['POST'])
@login_required
@admin_required
def update_availability():
    teacher_id = request.form.get('teacher_id', type=int)
    if not teacher_id:
        flash('Select a teacher.', 'danger')
        return redirect(url_for('admin.availability'))

    # Delete existing availability for this teacher
    TeacherAvailability.query.filter_by(teacher_id=teacher_id).delete()

    slots = TimeSlot.query.order_by(TimeSlot.slot_number).all()
    for day in DAYS:
        for slot in slots:
            key = f'{day}_{slot.slot_number}'
            is_avail = bool(request.form.get(key))
            db.session.add(TeacherAvailability(
                teacher_id=teacher_id, day=day,
                slot=slot.slot_number, is_available=is_avail
            ))
    db.session.commit()
    flash('Availability updated.', 'success')
    return redirect(url_for('admin.availability'))


# ──────────────────────────────────────────────────────────────────────
# Timetable Generation & View
# ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/timetables')
@login_required
@admin_required
def timetables():
    timetables = Timetable.query.order_by(Timetable.generated_at.asc()).all()
    active_tt = Timetable.query.filter_by(is_active=True).first()
    return render_template('admin/timetable_list.html', timetables=timetables, active_tt=active_tt)


@admin_bp.route('/timetable/generate', methods=['GET', 'POST'])
@login_required
@admin_required
def generate_timetable():
    if request.method == 'POST':
        group_id = request.form.get('group_id', type=int)
        tt_name  = (request.form.get('tt_name') or '').strip()

        group = None
        if group_id != 0:
            group = StudentGroup.query.get_or_404(group_id)
            if not tt_name:
                tt_name = f'{group.name} — {datetime.now().strftime("%b %Y")}'
        else:
            if not tt_name:
                tt_name = f'All Classes — {datetime.now().strftime("%b %Y")}'


        # ── Pre-flight check ──────────────────────────────────────
        problems = preflight_check(target_group_id=(None if group_id == 0 else group_id))
        if problems:
            for p in problems:
                flash(p, 'danger')
            return redirect(url_for('admin.generate_timetable'))

        # ── Initialise New Timetable ─────────────────────────────
        tt = Timetable(name=tt_name, status='draft')
        db.session.add(tt)
        db.session.flush()

        active_tt = Timetable.query.filter_by(is_active=True).first()
        
        # ── Smart Merge: Copy existing entries if generating for specific class ─
        if group_id != 0 and active_tt:
            existing_entries = TimetableEntry.query.filter(
                TimetableEntry.timetable_id == active_tt.id,
                TimetableEntry.group_id != group_id
            ).all()
            for old_entry in existing_entries:
                db.session.add(TimetableEntry(
                    timetable_id=tt.id,
                    subject_id=old_entry.subject_id,
                    teacher_id=old_entry.teacher_id,
                    room_id=old_entry.room_id,
                    group_id=old_entry.group_id,
                    day=old_entry.day,
                    slot_id=old_entry.slot_id,
                    type=old_entry.type
                ))
            db.session.flush()

        # ── Generate New Entries ──────────────────────────────────
        try:
            engine  = TimetableEngine()
            # If group_id is 0, generate for all. Otherwise, target the specific class.
            target = None if group_id == 0 else group_id
            entries = engine.generate(tt.id, target_group_id=target)
        except Exception as e:
            db.session.rollback()
            flash(f'Generation error: {str(e)}', 'danger')
            return redirect(url_for('admin.generate_timetable'))

        if entries is None:
            db.session.rollback()
            flash(
                'Could not find a feasible timetable after many attempts. '
                'Try reducing lectures per week, adding more time slots or rooms, '
                'or relaxing teacher availability constraints.',
                'danger'
            )
            return redirect(url_for('admin.generate_timetable'))

        for entry in entries:
            db.session.add(entry)
        db.session.commit()

        target_name = "All Classes" if group_id == 0 else group.name
        flash(f'Timetable "{tt_name}" for {target_name} generated successfully!', 'success')
        return redirect(url_for('admin.view_timetable', timetable_id=tt.id))

    # ── GET — build group summaries for preview ────────────────────
    active_tt = Timetable.query.filter_by(is_active=True).first()
    occupied_group_ids = set()
    if active_tt:
        occupied_group_ids = {e.group_id for e in TimetableEntry.query.filter_by(timetable_id=active_tt.id).all()}

    group_summaries = []
    for g in StudentGroup.query.all():
        is_occupied = (g.id in occupied_group_ids)

        dept = Department.query.get(g.department_id)
        subjects = []
        for gs in GroupSubject.query.filter_by(group_id=g.id).all():
            subj = Subject.query.get(gs.subject_id)
            if not subj:
                continue
            ts      = TeacherSubject.query.filter_by(subject_id=subj.id).first()
            teacher = User.query.get(ts.teacher_id) if ts else None
            subjects.append({
                'name':         subj.name,
                'lpw':          subj.lectures_per_week,
                'lab':          subj.requires_lab,
                'teacher_name': teacher.name if teacher else '⚠️ No teacher assigned',
                'has_teacher':  teacher is not None,
            })
        group_summaries.append({
            'id':            g.id,
            'name':          g.name,
            'dept':          dept.name if dept else '—',
            'year':          g.year,
            'student_count': g.student_count,
            'subjects':      subjects,
            'ready':         len(subjects) > 0 and all(s['has_teacher'] for s in subjects),
            'is_occupied':   is_occupied
        })

    return render_template('admin/generate.html', group_summaries=group_summaries)


@admin_bp.route('/timetable/<int:timetable_id>')
@login_required
@admin_required
def view_timetable(timetable_id):
    tt      = Timetable.query.get_or_404(timetable_id)
    entries = TimetableEntry.query.filter_by(timetable_id=timetable_id).all()
    slots   = TimeSlot.query.order_by(TimeSlot.slot_number).all()
    groups  = StudentGroup.query.all()

    filter_group = request.args.get('group_id', type=int)
    show_all = request.args.get('show_all', type=int)

    # Auto-detect target group only if no group or "show all" flag is explicitly set in URL params
    if "group_id" not in request.args and not show_all:
        for group in groups:
            if group.name in tt.name:
                filter_group = group.id
                break

    # Build grid per group
    grids = {}
    for group in groups:
        if filter_group and group.id != filter_group:
            continue
            
        group_entries = [e for e in entries if e.group_id == group.id]
        
        grid = {day: {slot.id: None for slot in slots} for day in DAYS}
        for e in group_entries:
            grid[e.day][e.slot_id] = e
        grids[group] = grid

    # Validation
    conflicts = validate_timetable(entries)
    conflict_count = sum(len(v) for v in conflicts.values())

    return render_template('admin/view_timetable.html',
                           tt=tt, grids=grids, slots=slots,
                           days=DAYS, groups=groups,
                           filter_group=filter_group,
                           conflicts=conflicts,
                           conflict_count=conflict_count)


@admin_bp.route('/timetable/<int:timetable_id>/activate', methods=['POST'])
@login_required
@admin_required
def activate_timetable(timetable_id):
    # Deactivate all others
    Timetable.query.update({'is_active': False, 'status': 'archived'})
    tt = Timetable.query.get_or_404(timetable_id)
    tt.is_active = True
    tt.status = 'active'
    db.session.commit()
    flash(f'"{tt.name}" is now the active timetable.', 'success')
    return redirect(url_for('admin.view_timetable', timetable_id=timetable_id))


@admin_bp.route('/timetable/<int:timetable_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_timetable(timetable_id):
    tt = Timetable.query.get_or_404(timetable_id)
    
    # Allow deletion even if active, but inform the user.
    was_active = tt.is_active
    
    try:
        # Cascade should handle this, but being explicit for safety
        db.session.delete(tt)
        db.session.commit()
        
        msg = f'Timetable "{tt.name}" deleted successfully.'
        if was_active:
            msg += ' (The active timetable has been removed; you may need to activate another one if history remains.)'
        
        flash(msg, 'info')
    except Exception as e:
        db.session.rollback()
        flash(f'Deletion error: {str(e)}', 'danger')
        
    return redirect(url_for('admin.timetables'))


@admin_bp.route('/profile', methods=['GET', 'POST'])
@login_required
@admin_required
def profile():
    if request.method == 'POST':
        from flask_login import current_user
        current_user.name = request.form.get('name', current_user.name).strip()
        current_user.email = request.form.get('email', current_user.email).strip()
        
        password = request.form.get('password')
        if password:
            current_user.set_password(password)
            
        current_user.college_name = request.form.get('college_name', '').strip()
        
        db.session.commit()
        flash('Profile updated successfully.', 'success')
        return redirect(url_for('admin.profile'))
    return render_template('admin/profile.html')


# Root redirect
@admin_bp.route('/')
@login_required
@admin_required
def index():
    return redirect(url_for('admin.dashboard'))
