import sys
import os

print("Python executable:", sys.executable)
print("Python version:", sys.version)

try:
    print("Attempting to import flask...")
    import flask
    print("flask imported successfully! version:", flask.__version__)

    print("Attempting to import SQLAlchemy...")
    from flask_sqlalchemy import SQLAlchemy
    print("SQLAlchemy imported successfully!")

    print("Attempting to import login_manager...")
    from flask_login import LoginManager
    print("LoginManager imported successfully!")

except Exception as e:
    print("Import error:", str(e))
    import traceback
    traceback.print_exc()

print("Script finished!")
