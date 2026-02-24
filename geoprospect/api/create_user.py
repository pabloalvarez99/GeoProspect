"""Run once to create an admin user: python -m geoprospect.api.create_user admin secret"""
import sys
from geoprospect.api.database import engine, Base, SessionLocal
from geoprospect.api.models import User
import geoprospect.api.models  # noqa — registers models
from geoprospect.api.auth import hash_password

Base.metadata.create_all(engine)

username, password = sys.argv[1], sys.argv[2]
with SessionLocal() as db:
    if db.query(User).filter(User.username == username).first():
        print(f"User '{username}' already exists")
    else:
        db.add(User(username=username, hashed_password=hash_password(password)))
        db.commit()
        print(f"Created user '{username}'")
