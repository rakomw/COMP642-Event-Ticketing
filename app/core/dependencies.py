from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy.orm import Session as OrmSession

from app.core.security import token_user_id
from app.db.postgres import Session, get_session
from app.models.sql import User

Database = Annotated[OrmSession, Depends(get_session)]
bearer = HTTPBearer()


def unauthorized():
    return HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Bearer"})


def current_user(token: Annotated[HTTPAuthorizationCredentials, Depends(bearer)]) -> User:
    try:
        user_id = token_user_id(token.credentials)
    except (InvalidTokenError, ValueError) as error:
        raise unauthorized() from error
    if not 0 < user_id < 2**63:
        raise unauthorized()
    with Session() as session:
        user = session.get(User, user_id)
    if user is None:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def admin_user(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    return user


Admin = Annotated[User, Depends(admin_user)]
