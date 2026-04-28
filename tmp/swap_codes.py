from app import create_app, db
from app.models import Subject

app = create_app()
with app.app_context():
    s1 = Subject.query.filter_by(code='CS305').first()
    s2 = Subject.query.filter_by(code='CS303').first()
    
    if s1 and s2:
        print(f"Swapping {s1.name} ({s1.code}) and {s2.name} ({s2.code})")
        # Use a temporary code to bypass unique constraint
        s1.code = 'TEMP_SWAP'
        db.session.commit()
        
        s1.code = 'CS303' # Now CS303 is available
        s2.code = 'CS305'
        db.session.commit()
        print("Swap successful!")
    else:
        print("Error: One or both subjects not found.")
