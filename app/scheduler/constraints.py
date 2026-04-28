"""
Constraint definitions for the timetable scheduler.
These are also used by the admin view to validate manually edited schedules.
"""


def check_teacher_conflict(entries):
    """Returns list of (entry_a, entry_b) pairs where teacher is double-booked."""
    conflicts = []
    for i, a in enumerate(entries):
        for b in entries[i+1:]:
            if a.teacher_id == b.teacher_id and a.day == b.day and a.slot_id == b.slot_id:
                conflicts.append((a, b))
    return conflicts


def check_room_conflict(entries):
    """Returns list of (entry_a, entry_b) pairs where room is double-booked."""
    conflicts = []
    for i, a in enumerate(entries):
        for b in entries[i+1:]:
            if a.room_id == b.room_id and a.day == b.day and a.slot_id == b.slot_id:
                conflicts.append((a, b))
    return conflicts


def check_group_conflict(entries):
    """Returns list of (entry_a, entry_b) pairs where student group is double-booked."""
    conflicts = []
    for i, a in enumerate(entries):
        for b in entries[i+1:]:
            if a.group_id == b.group_id and a.day == b.day and a.slot_id == b.slot_id:
                conflicts.append((a, b))
    return conflicts


def validate_timetable(entries):
    """
    Run all hard constraint checks.
    Returns dict: {'teacher': [...], 'room': [...], 'group': [...]}
    Empty lists mean no conflicts.
    """
    return {
        'teacher': check_teacher_conflict(entries),
        'room':    check_room_conflict(entries),
        'group':   check_group_conflict(entries),
    }


def count_teacher_hours(entries):
    """Returns {teacher_id: total_hours_per_week}."""
    hours = {}
    for e in entries:
        hours[e.teacher_id] = hours.get(e.teacher_id, 0) + 1
    return hours


def room_utilisation(entries, total_slots):
    """Returns {room_id: utilisation_float (0..1)}."""
    usage = {}
    for e in entries:
        usage[e.room_id] = usage.get(e.room_id, 0) + 1
    return {rid: cnt / total_slots for rid, cnt in usage.items()}
