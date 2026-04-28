import os
import sys
import argparse
from datetime import datetime
from app import create_app, db
from app.models import (
    User, Department, Room, Subject, TeacherSubject,
    TeacherAvailability, TimeSlot, StudentGroup, GroupSubject,
    Timetable, TimetableEntry
)
from app.scheduler.engine import TimetableEngine, preflight_check

def init_db():
    """Initializes the database with sample data."""
    # Importing it directly to avoid side effects of __name__ == '__main__'
    import init_db
    # init_db.py already runs the initialization inside its file-level logic.
    print("[CLI] Database initialization triggered.")

def list_classes():
    """Lists all student groups."""
    groups = StudentGroup.query.all()
    if not groups:
        print("[!] No student groups found.")
        return
    print("\nAvailable Classes (Student Groups):")
    print("-" * 60)
    for g in groups:
        dept = Department.query.get(g.department_id)
        print(f"ID: {g.id:2} | Name: {g.name:25} | Dept: {dept.name if dept else 'None'}")

def generate_timetable(group_id, name=None):
    """Generates a timetable for a specific class."""
    group = StudentGroup.query.get(group_id)
    if not group:
        print(f"[!] Class with ID {group_id} not found.")
        return

    if not name:
        name = f"{group.name} - {datetime.now().strftime('%b %Y')}"

    # Check for problems
    problems = preflight_check()
    if problems:
        print("\n[!] Pre-flight check failed:")
        for p in problems:
            print(f"  - {p}")
        return

    print(f"\n[+] Generating timetable for {group.name}...")
    tt = Timetable(name=name, status='draft')
    db.session.add(tt)
    db.session.flush()

    try:
        engine = TimetableEngine()
        entries = engine.generate(tt.id)
    except Exception as e:
        db.session.rollback()
        print(f"[!] Generation error: {str(e)}")
        return

    if entries is None:
        db.session.rollback()
        print("[!] Failed to find a feasible timetable.")
        return

    for entry in entries:
        db.session.add(entry)
    db.session.commit()
    print(f"[OK] Timetable '{name}' generated successfully with {len(entries)} entries!")
    print(f"[TIP] Run 'python cli.py show {tt.id}' to view it.")

def show_timetable(timetable_id):
    """Shows a formatted timetable in the console."""
    tt = Timetable.query.get(timetable_id)
    if not tt:
        print(f"[!] Timetable with ID {timetable_id} not found.")
        return

    entries = TimetableEntry.query.filter_by(timetable_id=timetable_id).all()
    if not entries:
        print("[!] This timetable has no entries.")
        return

    slots = TimeSlot.query.order_by(TimeSlot.slot_number).all()
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']

    print(f"\nTimetable: {tt.name}")
    print("=" * 100)
    # Header
    print(f"{'Slot':20}", end="")
    for day in days:
        print(f"{day:16}", end="")
    print("\n" + "-" * 100)

    # Grid
    for slot in slots:
        print(f"{slot.label:20}", end="")
        for day in days:
            match = next((e for e in entries if e.day == day and e.slot_id == slot.id), None)
            if match:
                subj = Subject.query.get(match.subject_id)
                room = Room.query.get(match.room_id)
                print(f"{subj.code:8} ({room.name[:5]})", end=" ")
            else:
                print(f"{'---':16}", end="")
        print()
    print("=" * 100)

app = create_app()

def main():
    parser = argparse.ArgumentParser(description="Academic Timetable System CLI")
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Command: init
    subparsers.add_parser("init", help="Initialize the database with sample data")

    # Command: list
    subparsers.add_parser("list", help="List all available classes (Student Groups)")

    # Command: generate
    gen_parser = subparsers.add_parser("generate", help="Generate a new timetable")
    gen_parser.add_argument("class_id", type=int, help="ID of the student group")
    gen_parser.add_argument("--name", type=str, help="Custom name for the timetable")

    # Command: show
    show_parser = subparsers.add_parser("show", help="Show a generated timetable")
    show_parser.add_argument("id", type=int, help="ID of the timetable")

    args = parser.parse_args()

    with app.app_context():
        if args.command == "init":
            init_db()
        elif args.command == "list":
            list_classes()
        elif args.command == "generate":
            generate_timetable(args.class_id, args.name)
        elif args.command == "show":
            show_timetable(args.id)
        else:
            parser.print_help()

if __name__ == "__main__":
    main()
