"""Usage: python -m app.create_user BADGE [--admin]"""
import getpass
import sys

from backend.config import Settings
from database import User, make_sessionmaker
from backend.security import hash_password

with make_sessionmaker(Settings().database_url)() as db:
    db.add(User(
        badge_number=sys.argv[1],
        password_hash=hash_password(getpass.getpass()),
        role="admin" if "--admin" in sys.argv else "investigator",
    ))
    db.commit()
