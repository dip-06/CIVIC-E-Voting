import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Voter, OTPCode
from ..schemas import RegisterRequest, VerifyOTPRequest, TokenResponse
from ..auth import generate_otp, create_access_token, OTP_EXPIRE_MINUTES

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register")
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    voter = db.query(Voter).filter(Voter.email == req.email).first()
    if voter is None:
        voter = Voter(email=req.email)
        db.add(voter)
        db.commit()
        db.refresh(voter)

    code = generate_otp()
    expires_at = datetime.datetime.utcnow() + datetime.timedelta(minutes=OTP_EXPIRE_MINUTES)
    otp = OTPCode(email=req.email, code=code, expires_at=expires_at)
    db.add(otp)
    db.commit()

    
    print(f"\n[DEMO OTP] {req.email} -> {code} (expires in {OTP_EXPIRE_MINUTES} min)\n")

    return {"message": "OTP sent (check server console for the demo code)"}


@router.post("/verify-otp", response_model=TokenResponse)
def verify_otp(req: VerifyOTPRequest, db: Session = Depends(get_db)):
    otp = (
        db.query(OTPCode)
        .filter(OTPCode.email == req.email, OTPCode.code == req.code, OTPCode.used == False)  # noqa: E712
        .order_by(OTPCode.id.desc())
        .first()
    )
    if otp is None:
        raise HTTPException(status_code=400, detail="Invalid code")
    if otp.expires_at < datetime.datetime.utcnow():
        raise HTTPException(status_code=400, detail="Code expired")

    otp.used = True
    voter = db.query(Voter).filter(Voter.email == req.email).first()
    voter.is_verified = True
    db.commit()

    token = create_access_token(voter.id)
    return TokenResponse(access_token=token)
