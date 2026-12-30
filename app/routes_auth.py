from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from schemas import Login

from .database import User
from .security import check_password, get_db, make_token

router = APIRouter(prefix="/api/v1/auth")


@router.post("/login")
def login(body: Login, request: Request, db=Depends(get_db)):
    user = db.scalar(select(User).where(User.badge_number == body.badge_number))
    if not user or not check_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    return {"access_token": make_token(user, request.app.state.settings.jwt_secret), "role": user.role}
