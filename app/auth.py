import os
import random
import datetime
from jose import jwt, JWTError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import Voter

SECRET_KEY = os.environ.get("JWT_SECRET", "dev-secret-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
OTP_EXPIRE_MINUTES = 5

bearer_scheme = HTTPBearer(auto_error=False)


def generate_otp() -> str:
    return f"{random.randint(0, 999999):06d}"


def create_access_token(voter_id: int) -> str:
    expire = datetime.datetime.utcnow() + datetime.timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(voter_id), "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_voter(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Voter:
    credentials_exception = HTTPException(...)  # unchanged
    if credentials is None:
        raise credentials_exception
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        voter_id = payload.get("sub")
        if voter_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    voter = db.query(Voter).filter(Voter.id == int(voter_id)).first()
    if voter is None:
        raise credentials_exception
    return voter
