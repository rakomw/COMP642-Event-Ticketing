from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.dependencies import CurrentUser, Database, unauthorized
from app.core.security import hash_password, issue_token, verify_password
from app.models.api import Credentials, Registration
from app.models.sql import User

router = APIRouter(tags=["users"])


def user_fields(user):
    return {"id": user.id, "email": user.email, "display_name": user.display_name, "role": user.role}


@router.post("/users", status_code=201)
def register(body: Registration, session: Database):
    user = User(
        email=body.email, display_name=body.display_name,
        password_hash=hash_password(body.password), role="user",
    )
    try:
        with session.begin():
            session.add(user)
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) != "23505":
            raise
        raise HTTPException(409, "An account already uses this email") from error
    return user_fields(user)


@router.post("/auth/login")
def login(body: Credentials, session: Database):
    user = session.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise unauthorized()
    return {"access_token": issue_token(user.id), "token_type": "bearer"}


@router.get("/users/me")
def me(user: CurrentUser):
    return user_fields(user)
