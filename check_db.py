import sqlite3
import os

db_path = 'timetable.db'
if not os.path.exists(db_path):
    print(f"Database file {db_path} not found.")
else:
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("PRAGMA integrity_check;")
        result = cursor.fetchone()
        print(f"Integrity check: {result[0]}")
        
        cursor.execute("SELECT COUNT(*) FROM users;")
        user_count = cursor.fetchone()[0]
        print(f"User count: {user_count}")
        
        conn.close()
    except Exception as e:
        print(f"Error checking database: {e}")
