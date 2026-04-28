from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from app.teacher import teacher_bp
from app.models import (
    User, TimetableEntry, Timetable, TimeSlot, StudentGroup,
    TeacherAvailability, TeacherSubject, Subject
)
from app import db
from app.scheduler.engine import DAYS


def teacher_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'teacher':
            from flask import abort
            abort(403)
        return f(*args, **kwargs)
    return decorated


@teacher_bp.route('/')
@teacher_bp.route('/schedule')
@login_required
@teacher_required
def schedule():
    from flask import request
    active_tt = Timetable.query.filter_by(is_active=True).first()
    slots = TimeSlot.query.order_by(TimeSlot.slot_number).all()
    
    # Optional filter for a specific class
    filter_group_id = request.args.get('group_id', type=int)
    show_all = request.args.get('show_all', type=int)

    entries = []
    grid = {day: {slot.id: None for slot in slots} for day in DAYS}

    # Groups this teacher actually teaches in the active timetable
    teaching_groups = []
    if active_tt:
        teaching_groups = db.session.query(StudentGroup).join(TimetableEntry).filter(
            TimetableEntry.timetable_id == active_tt.id,
            TimetableEntry.teacher_id == current_user.id
        ).distinct().all()

        query = TimetableEntry.query.filter_by(timetable_id=active_tt.id)
        
        if show_all:
             # View EVERYTHING (all classes)
             pass 
        elif filter_group_id:
            # View specific group's timetable
            query = query.filter_by(group_id=filter_group_id)
        else:
            # DEFAULT: View only this teacher's personal schedule
            query = query.filter_by(teacher_id=current_user.id)
        
        entries = query.all()
        for e in entries:
            grid[e.day][e.slot_id] = e

    all_groups = StudentGroup.query.all()
    assigned_subjects = TeacherSubject.query.filter_by(teacher_id=current_user.id).all()

    return render_template('teacher/schedule.html',
                           active_tt=active_tt,
                           entries=entries,
                           grid=grid,
                           slots=slots,
                           days=DAYS,
                           all_groups=all_groups,
                           teaching_groups=teaching_groups,
                           filter_group_id=filter_group_id,
                           show_all=show_all,
                           assigned_subjects=assigned_subjects)


@teacher_bp.route('/availability', methods=['GET', 'POST'])
@login_required
@teacher_required
def availability():
    slots = TimeSlot.query.order_by(TimeSlot.slot_number).all()

    if request.method == 'POST':
        TeacherAvailability.query.filter_by(teacher_id=current_user.id).delete()
        for day in DAYS:
            for slot in slots:
                key = f'{day}_{slot.slot_number}'
                is_avail = bool(request.form.get(key))
                db.session.add(TeacherAvailability(
                    teacher_id=current_user.id,
                    day=day,
                    slot=slot.slot_number,
                    is_available=is_avail
                ))
        db.session.commit()
        flash('Availability updated successfully.', 'success')
        return redirect(url_for('teacher.availability'))

    avail_data = {}
    for av in TeacherAvailability.query.filter_by(teacher_id=current_user.id).all():
        avail_data[(av.day, av.slot)] = av.is_available

    return render_template('teacher/availability.html',
                           slots=slots,
                           days=DAYS,
                           avail_data=avail_data)
