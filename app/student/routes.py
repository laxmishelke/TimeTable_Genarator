from flask import render_template, abort
from flask_login import login_required, current_user
from app.student import student_bp
from app.models import (
    Timetable, TimetableEntry, TimeSlot, StudentGroup,
    StudentGroupMember, Subject
)
from app.scheduler.engine import DAYS


def student_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'student':
            abort(403)
        return f(*args, **kwargs)
    return decorated


@student_bp.route('/')
@student_bp.route('/schedule')
@login_required
@student_required
def schedule():
    from flask import request
    active_tt = Timetable.query.filter_by(is_active=True).first()
    slots = TimeSlot.query.order_by(TimeSlot.slot_number).all()

    # Find student's own group
    membership = StudentGroupMember.query.filter_by(student_id=current_user.id).first()
    my_group = StudentGroup.query.get(membership.group_id) if membership else None
    
    # Check if a specific group is requested (filter)
    filter_group_id = request.args.get('group_id', type=int)
    
    # The group to display
    display_group = None
    if filter_group_id:
        display_group = StudentGroup.query.get(filter_group_id)
    else:
        display_group = my_group

    entries = []
    grid = {day: {slot.id: None for slot in slots} for day in DAYS}

    if active_tt and display_group:
        entries = TimetableEntry.query.filter_by(
            timetable_id=active_tt.id,
            group_id=display_group.id
        ).all()
        for e in entries:
            grid[e.day][e.slot_id] = e

    groups = StudentGroup.query.all()
    return render_template('student/schedule.html',
                           active_tt=active_tt,
                           group=display_group,
                           my_group=my_group,
                           groups=groups,
                           entries=entries,
                           grid=grid,
                           slots=slots,
                           days=DAYS)
