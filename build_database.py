from config import app, db
from models import Note, Person

with app.app_context():

    db.create_all()

    print("Database tables checked successfully.")
    print("Existing person records have been preserved.")
