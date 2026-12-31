import hashlib
import hmac
import os
from datetime import timedelta

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from database import AuditLog, User, ensure_schema, now


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        salt = bytes.fromhex(stored.split("$")[0])
        return hmac.compare_digest(hash_password(password, salt), stored)
    except (ValueError, AttributeError, TypeError):  # damaged or empty record
        return False


def make_token(user: User, secret: str) -> str:
    return jwt.encode({"sub": str(user.id), "exp": now() + timedelta(hours=8)}, secret, "HS256")


def get_db(request: Request):
    sessions = request.app.state.sessions
    if not sessions.ready:  # retry once the database is reachable
        sessions.ready = ensure_schema(sessions.engine)
    with sessions() as db:
        yield db


def current_user(
    request: Request,
    cred: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    db=Depends(get_db),
) -> User:
    try:
        claims = jwt.decode(cred.credentials, request.app.state.settings.jwt_secret, ["HS256"])
        user = db.get(User, int(claims["sub"]))
    except (AttributeError, jwt.PyJWTError, KeyError, ValueError):
        user = None
    if not user:
        raise HTTPException(401, "Not authenticated")
    return user


def audit(db, user: User, action: str, target: str):
    db.add(AuditLog(user_id=user.id, action=action, target=target))
