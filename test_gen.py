import sys
from app import create_app, db
from app.models import Timetable, StudentGroup
from app.scheduler.engine import TimetableEngine, preflight_check
import traceback

app = create_app()
app.app_context().push()

active = Timetable.query.filter_by(is_active=True).first()
print("Active TT:", active)

# Let's say we want to generate for group 2
groups = StudentGroup.query.all()
if len(groups) > 0:
    for target in groups:
        print(f"--- Trying for {target.name} (id: {target.id}) ---")
        probs = preflight_check(target.id)
        if probs:
            print("Preflight problems:", probs)
            continue
            
        try:
            engine = TimetableEngine()
            entries = engine.generate(999, target_group_id=target.id)
            if entries:
                print(f"Generated {len(entries)} entries successfully!")
            else:
                print("Failed: entries is None")
        except Exception as e:
            traceback.print_exc()

print("--- Trying for ALL (id: None) ---")
probs = preflight_check(None)
if probs:
    print("Preflight problems:", probs)
else:
    try:
        engine = TimetableEngine()
        entries = engine.generate(999, target_group_id=None)
        if entries:
            print(f"Generated {len(entries)} entries successfully!")
        else:
            print("Failed: entries is None")
    except Exception as e:
        traceback.print_exc()
