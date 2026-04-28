"""
Constraint-Optimised Timetable Engine
======================================
Algorithm:
  Phase 1 — Pre-flight validation (fast fail with descriptive messages)
  Phase 2 — Variable ordering by MRV (Minimum Remaining Values):
             Most-constrained lecture slots are scheduled FIRST so hard
             variables get the widest choice of slots before the schedule
             fills up.
  Phase 3 — Randomised greedy placement with:
             * Room preference score  (smallest-fitting room first, saves
               larger rooms for bigger classes)
             * Teacher load balancing (prefer under-used teachers)
             * Availability respect   (blocked slots skipped)
  Phase 4 — Stochastic restart (up to MAX_RETRIES) to escape local dead-ends.

Hard constraints enforced on every placement:
  C1. No teacher double-booking            (teacher x day x slot unique)
  C2. No room double-booking               (room    x day x slot unique)
  C3. No student-group double-booking      (group   x day x slot unique)
  C4. Teacher availability                 (TeacherAvailability records)
  C5. Room capacity >= group student count
  C6. Lab subject -> lab room only
  C7. Same subject <= 1 lecture per day per group
  C8. Each subject gets exactly lectures_per_week slots
  C9. Shift compliance                     (slot.shift == department.shift)
"""

import random
import math
from app.models import (
    Subject, TeacherSubject, TeacherAvailability, TimeSlot,
    StudentGroup, GroupSubject, Room, TimetableEntry, User, Timetable
)

DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
MAX_RETRIES = 500   # stochastic restart budget


# ──────────────────────────────────────────────────────────────────────────────
# Pre-flight check  (call before generating to surface config errors early)
# ──────────────────────────────────────────────────────────────────────────────

def preflight_check(target_group_id=None):
    """
    Returns a list of human-readable problem strings.
    Empty list  ->  configuration looks feasible, proceed with generation.
    """
    problems = []

    rooms    = Room.query.all()
    teachers = User.query.filter_by(role='teacher').all()
    slots    = TimeSlot.query.all()
    
    if target_group_id:
        groups = [StudentGroup.query.get(target_group_id)]
    else:
        groups = StudentGroup.query.all()

    if not rooms:
        problems.append("No rooms defined. Add at least one room.")
        return problems          # nothing else makes sense without rooms
    if not teachers:
        problems.append("No teachers defined. Add at least one teacher.")
    if not slots:
        problems.append("No time slots defined. Add time slots first.")
    if not groups or (target_group_id and not groups[0]):
        problems.append("Target student group not found.")
        return problems

    if problems:
        return problems

    # Build teacher -> {subject_ids} map
    teacher_subject_map = {}
    for ts in TeacherSubject.query.all():
        teacher_subject_map.setdefault(ts.teacher_id, set()).add(ts.subject_id)

    # C1: every group-subject must have at least one capable teacher
    seen_subj_teacher_warn = set()
    for group in groups:
        for gs in GroupSubject.query.filter_by(group_id=group.id).all():
            subj = Subject.query.get(gs.subject_id)
            if not subj or subj.id in seen_subj_teacher_warn:
                continue
            capable = [t for t in teachers
                       if subj.id in teacher_subject_map.get(t.id, set())]
            if not capable:
                seen_subj_teacher_warn.add(subj.id)
                problems.append(
                    f"Subject '{subj.name}' (group '{group.name}') has no "
                    f"teacher assigned. Assign a teacher to this subject."
                )

    # C2: every group-subject must have at least one suitable room
    seen_subj_room_warn = set()
    for group in groups:
        for gs in GroupSubject.query.filter_by(group_id=group.id).all():
            subj = Subject.query.get(gs.subject_id)
            if not subj:
                continue
            suitable_lecture = _filter_rooms(subj, group.student_count, rooms, is_lab_session=False)
            needs_lab = subj.requires_lab and subj.labs_per_week > 0
            suitable_lab = _filter_rooms(subj, group.student_count, rooms, is_lab_session=True) if needs_lab else True
            
            key = (subj.id, group.id)
            if not suitable_lecture and key not in seen_subj_room_warn:
                seen_subj_room_warn.add(key)
                problems.append(f"No lecture/seminar room with capacity >= {group.student_count} found for '{subj.name}'.")
            
            if needs_lab and not suitable_lab and key not in seen_subj_room_warn:
                seen_subj_room_warn.add(key)
                problems.append(f"Subject '{subj.name}' needs a lab room with capacity >= {group.student_count} but none exists.")

    # C3: overall slot capacity sanity check
    total_room_slots = len(slots) * len(DAYS) * len(rooms)
    total_lectures   = sum(
        subj.lectures_per_week
        for group in groups
        for gs in GroupSubject.query.filter_by(group_id=group.id).all()
        for subj in [Subject.query.get(gs.subject_id)]
        if subj
    )
    if total_lectures > total_room_slots > 0:
        problems.append(
            f"Scheduling demand exceeds capacity: {total_lectures} lectures/week "
            f"needed but only {total_room_slots} roomxslot combinations exist. "
            f"Add more time slots or rooms."
        )

    # C4: teachers explicitly blocked for every slot they own subjects for
    avail_rows = {(a.teacher_id, a.day, a.slot): a.is_available
                  for a in TeacherAvailability.query.all()}
    teachers_with_records = {r[0] for r in avail_rows}

    for t in teachers:
        if t.id not in teachers_with_records:
            continue        # no records -> fully available by default
        if not teacher_subject_map.get(t.id):
            continue        # no subjects assigned -> irrelevant
        has_avail = any(v for (tid, _, _), v in avail_rows.items() if tid == t.id)
        if not has_avail:
            problems.append(
                f"Teacher '{t.name}' has subjects but is marked unavailable for "
                f"every slot. Update their availability to enable some slots."
            )

    return problems


def _filter_rooms(subject, student_count, rooms, is_lab_session=False):
    """Return rooms that satisfy capacity and type constraints."""
    out = []
    for r in rooms:
        # 1. Capacity check
        if r.capacity < student_count:
            continue
            
        # 2. Type check
        if is_lab_session:
            # Lab sessions MUST be in lab rooms
            if r.room_type == 'lab':
                out.append(r)
        else:
            # Lecture sessions MUST NOT be in lab rooms
            if r.room_type != 'lab':
                out.append(r)
    return out


# ──────────────────────────────────────────────────────────────────────────────
# Main Engine
# ──────────────────────────────────────────────────────────────────────────────

class TimetableEngine:
    """
    Constraint-Optimised Greedy Scheduler with MRV ordering and stochastic restart.
    """

    def __init__(self):
        self.days  = DAYS
        self.slots = TimeSlot.query.order_by(TimeSlot.slot_number).all()
        self.rooms = Room.query.all()
        self.teachers = User.query.filter_by(role='teacher').all()

        # ── Availability map  {teacher_id: {day: {slot_number: bool}}} ──────
        avail_rows = {
            (a.teacher_id, a.day, a.slot): a.is_available
            for a in TeacherAvailability.query.all()
        }
        self.avail = {}
        for t in self.teachers:
            self.avail[t.id] = {
                day: {
                    s.slot_number: avail_rows.get((t.id, day, s.slot_number), True)
                    for s in self.slots
                }
                for day in self.days
            }

        # ── Teacher -> subject_ids ────────────────────────────────────────────
        self.teacher_subjects = {
            t.id: [ts.subject_id
                   for ts in TeacherSubject.query.filter_by(teacher_id=t.id).all()]
            for t in self.teachers
        }

        # ── Total available slots per teacher (for load-balancing denominator) ──
        self.teacher_total_avail = {
            t.id: sum(
                1 for day in self.days for s in self.slots
                if self.avail[t.id][day][s.slot_number]
            )
            for t in self.teachers
        }

        # ── Quick-lookup caches ──────────────────────────────────────────────
        self.teacher_map = {t.id: t for t in self.teachers}
        self.room_map    = {r.id: r for r in self.rooms}
        self.slot_map    = {s.id: s for s in self.slots}

        # Pre-cache group objects and their department shift
        self.group_map = {g.id: g for g in StudentGroup.query.all()}
        self.group_shifts = {g.id: g.department.shift for g in self.group_map.values()}
        
        # Mirroring: map (group_id, subject_id, day, slot_id) -> 1
        active_tt = Timetable.query.filter_by(status='active').first()
        self.mirror = {}
        if active_tt:
            for entry in TimetableEntry.query.filter_by(timetable_id=active_tt.id).all():
                key = (entry.group_id, entry.subject_id, entry.day, entry.slot_id)
                self.mirror[key] = 1

    # ──────────────────────────────────────────────────────────────────────────
    def generate(self, timetable_id, target_group_id=None):
        """
        Main entry point for optimized, block-aware generation.
        """
        variables = self._build_and_order_variables(target_group_id)
        if not variables: return []
        
        for attempt in range(15):
            result = self._greedy_pass(variables, target_group_id)
            if result:
                entries = []
                for (gid, sid, type, idx, dur, bs), (day, b_slots, room, teacher) in result.items():
                    for s in b_slots:
                        entries.append(TimetableEntry(
                            timetable_id=timetable_id,
                            group_id=gid,
                            subject_id=sid,
                            teacher_id=teacher.id,
                            room_id=room.id,
                            day=day,
                            slot_id=s.id,
                            type=type
                        ))
                return entries
        return None

    def _build_and_order_variables(self, target_group_id=None):
        """
        Build (group_id, subject_id, type, index, duration, batch_size) for tasks.
        Includes Lab Batching logic if group size > lab capacity.
        """
        raw = []
        target_groups = [self.group_map[target_group_id]] if target_group_id else StudentGroup.query.all()
        for group in target_groups:
            for gs in GroupSubject.query.filter_by(group_id=group.id).all():
                subj = Subject.query.get(gs.subject_id)
                if not subj: continue
                
                teachers = self._capable_teachers(subj.id)
                
                # ── Lectures ──────────────────────────────────────────────────
                # Always add lectures for all subjects
                rooms = _filter_rooms(subj, group.student_count, self.rooms, is_lab_session=False)
                avail_count = self._get_avail_count(teachers)
                domain_size = max(avail_count * len(rooms), 1)
                diff = 1.0 / domain_size
                for i in range(subj.lectures_per_week):
                    raw.append((diff, group.id, subj.id, 'lecture', i, 1, group.student_count))
                
                # ── Labs (with Dynamic Batching) ──────────────────────────────
                if subj.requires_lab and subj.labs_per_week > 0:
                    lab_rooms = _filter_rooms(subj, group.student_count, self.rooms, is_lab_session=True)
                    if not lab_rooms: continue
                    
                    max_cap = max(r.capacity for r in lab_rooms)
                    needed_batches = math.ceil(group.student_count / max_cap)
                    batch_size = math.ceil(group.student_count / needed_batches)
                    
                    # Re-filter specific batch capacity
                    rooms = [r for r in lab_rooms if r.capacity >= batch_size]
                    if not rooms: continue
                    domain_size = max(avail_count * len(rooms), 1)
                    diff = (1.0 / domain_size) * 5.0 # High difficulty for labs
                    
                    for b in range(needed_batches):
                        batch_tag = f"Batch {chr(65+b)}" # Batch A, Batch B...
                        for i in range(subj.labs_per_week):
                            raw.append((diff, group.id, subj.id, f'lab_{batch_tag}', i, subj.lab_duration, batch_size))

        raw.sort(key=lambda x: (-x[0], random.random()))
        return [(g, s, t, i, d, bs) for _, g, s, t, i, d, bs in raw]

    def _get_avail_count(self, teachers):
        return sum(
            1 for t in teachers for d in self.days for s in self.slots
            if self.avail[t.id][d][s.slot_number]
        ) or 1

    def _greedy_pass(self, variables, target_group_id=None):
        """
        Calculate daily target density for balancing.
        """
        group_lectures = {}
        for g, _, _, _, d, _ in variables:
            group_lectures[g] = group_lectures.get(g, 0) + d
        
        target_density = {g: (count / 6.0) for g, count in group_lectures.items()}

        assignment   = {}
        occ_teacher  = set()   # (teacher_id, day, slot_id)
        occ_room     = set()   # (room_id,    day, slot_id)
        occ_group    = set()   # (group_id,   day, slot_id)
        occ_subj_day = set()   # (group_id, subject_id, day)
        teacher_load        = {}
        daily_group_count   = {}      # group_id -> day -> count
        daily_teacher_count = {}      # teacher_id -> day -> count

        # ── Pre-occupy constraints from current active timetable ──────────────
        active_tt = Timetable.query.filter_by(is_active=True).first()
        if active_tt and target_group_id is not None:
            for entry in TimetableEntry.query.filter_by(timetable_id=active_tt.id).all():
                # Hard block for this group, teacher, and room if it belongs to someone else
                if entry.group_id != target_group_id:
                    occ_teacher.add((entry.teacher_id, entry.day, entry.slot_id))
                    occ_room.add((entry.room_id, entry.day, entry.slot_id))
                    occ_group.add((entry.group_id, entry.day, entry.slot_id))
                    # Also count towards teacher load for balancing
                    teacher_load[entry.teacher_id] = teacher_load.get(entry.teacher_id, 0) + 1
                    dtc = daily_teacher_count.setdefault(entry.teacher_id, {})
                    dtc[entry.day] = dtc.get(entry.day, 0) + 1

        for var in variables:
            # var is (gid, sid, type, idx, duration, batch_size)
            gid, sid, type, idx, duration, bs = var
            placed = self._place(
                var, gid, sid, duration, bs, target_density,
                assignment, occ_teacher, occ_room, occ_group, occ_subj_day,
                teacher_load, daily_group_count, daily_teacher_count
            )
            if not placed: return None
        return assignment

    def _place(self, var, group_id, subject_id, duration, batch_size, target_density,
               assignment, occ_teacher, occ_room, occ_group, occ_subj_day,
               teacher_load, daily_group_count, daily_teacher_count):
        """
        Find best (day, start_slot, room, teacher) for a duration H block.
        """
        subject = Subject.query.get(subject_id)
        teachers_ok = self._capable_teachers(subject_id)
        is_lab = var[2].startswith('lab')
        rooms_ok    = _filter_rooms(subject, batch_size, self.rooms, is_lab_session=is_lab)

        if not teachers_ok or not rooms_ok: return False

        best_score = None
        best_choice = None

        days_iter = random.sample(self.days, len(self.days))
        for day in days_iter:
            # HARD CONSTRAINT: At most one "session" (lecture block or lab block) per subject per day.
            # This ensures that a subject with 4 lectures and 1 lab (5 sessions) is spread over 5 days.
            already_scheduled_today = any(
                val[0] == day and var_key[1] == subject_id and var_key[0] == group_id
                for (var_key, val) in assignment.items()
            )
            if already_scheduled_today:
                continue

            for i in range(len(self.slots) - duration + 1):
                block_slots = self.slots[i : i + duration]
                start_slot  = block_slots[0]
                
                group_busy = False
                for s in block_slots:
                    if (group_id, day, s.id) in occ_group: 
                        group_busy = True; break
                    if s.shift and s.shift != self.group_shifts[group_id]:
                        group_busy = True; break
                if group_busy: continue

                for room in rooms_ok:
                    room_busy = False
                    for s in block_slots:
                        if (room.id, day, s.id) in occ_room:
                            room_busy = True; break
                    if room_busy: continue

                    for teacher in teachers_ok:
                        teacher_busy = False
                        for s in block_slots:
                            if not self.avail[teacher.id][day].get(s.slot_number, True):
                                teacher_busy = True; break
                            if (teacher.id, day, s.id) in occ_teacher:
                                teacher_busy = True; break
                        if teacher_busy: continue

                        # Check for consecutiveness with same subject on same day
                        # Labs are blocks, so we check if this block is adjacent to another block/lecture
                        is_consecutive_same_subj = False
                        for (var_key, val) in assignment.items():
                            if val[0] == day and var_key[0] == group_id and var_key[1] == subject_id:
                                existing_slots = val[1]
                                for s1 in block_slots:
                                    for s2 in existing_slots:
                                        if abs(s1.slot_number - s2.slot_number) == 1:
                                            # Consecutive sessions of same subject only allowed if BOTH are labs (for batches)
                                            if not (var[2].startswith('lab') and var_key[2].startswith('lab')):
                                                is_consecutive_same_subj = True
                                            break
                                    if is_consecutive_same_subj: break
                            if is_consecutive_same_subj: break
                        
                        if is_consecutive_same_subj: continue

                        # ── Scoring ──────────────────────────────────────────
                        score = (room.capacity - batch_size) * 0.1
                        load = teacher_load.get(teacher.id, 0)
                        score += (load / max(self.teacher_total_avail.get(teacher.id, 1), 1)) * 5.0

                        # Penalize 2nd entry of same subject on same day to prefer spreading
                        already_has_subj = any(
                            val[0] == day and var_key[1] == subject_id and var_key[0] == group_id
                            for (var_key, val) in assignment.items()
                        )
                        if already_has_subj:
                            score += 50.0

                        # ── Teacher Load Balancing (Daily) ──
                        t_daily_load = daily_teacher_count.get(teacher.id, {}).get(day, 0)
                        if t_daily_load >= 3: # Discourage > 3 sessions per day
                            score += (t_daily_load - 1) * 30.0

                        # ── Group Load Balancing (Daily) ──
                        day_load = daily_group_count.get(group_id, {}).get(day, 0)
                        target = target_density.get(group_id, 2.0)
                        if day_load >= target:
                            score += (day_load - target + 1) * 20.0
                        
                        has_neighbor = False
                        if i > 0:
                            if (group_id, day, self.slots[i-1].id) in occ_group:
                                has_neighbor = True
                        if i + duration < len(self.slots):
                            if (group_id, day, self.slots[i + duration].id) in occ_group:
                                has_neighbor = True
                        
                        if has_neighbor:
                            score -= 20.0 
                        else:
                            score += (start_slot.slot_number * 0.3)

                        is_mirrored = False
                        for s in block_slots:
                            if (group_id, subject_id, day, s.id) in self.mirror:
                                is_mirrored = True; break
                        if is_mirrored:
                            score -= 60.0

                        if best_score is None or score < best_score:
                            best_score = score
                            best_choice = (day, block_slots, room, teacher)

        if not best_choice: return False

        day, b_slots, room, teacher = best_choice
        for s in b_slots:
            occ_teacher.add((teacher.id, day, s.id))
            occ_room.add((room.id, day, s.id))
            occ_group.add((group_id, day, s.id))
        
        occ_subj_day.add((group_id, subject_id, day))
        teacher_load[teacher.id] = teacher_load.get(teacher.id, 0) + duration
        
        dgc = daily_group_count.setdefault(group_id, {})
        dgc[day] = dgc.get(day, 0) + duration

        dtc = daily_teacher_count.setdefault(teacher.id, {})
        dtc[day] = dtc.get(day, 0) + duration
        
        assignment[var] = (day, b_slots, room, teacher)
        return True

    def _capable_teachers(self, subject_id):
        """Return teacher objects who can teach this subject."""
        return [
            self.teacher_map[t_id]
            for t_id, subj_ids in self.teacher_subjects.items()
            if subject_id in subj_ids and t_id in self.teacher_map
        ]
