"""Usage: python -m scripts.create_user BADGE [--admin]"""
import getpass
import sys

from app.auth import hash_password
from app.config import Settings
from app.database import User, make_sessionmaker

with make_sessionmaker(Settings().database_url)() as db:
    db.add(User(
        badge_number=sys.argv[1],
        password_hash=hash_password(getpass.getpass()),
        role="admin" if "--admin" in sys.argv else "investigator",
    ))
    db.commit()
