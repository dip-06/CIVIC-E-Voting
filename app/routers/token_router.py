from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import get_current_voter
from ..crypto_utils import get_blind_signing_public_params, sign_blinded_value
from ..database import get_db

router = APIRouter(prefix="/token", tags=["Blind Token"])


@router.get("/public-key", response_model=schemas.BlindSigningPublicKeyResponse)
def get_token_signing_key():
    params = get_blind_signing_public_params()
    return schemas.BlindSigningPublicKeyResponse(**params)


@router.post("/blind-sign", response_model=schemas.BlindSignResponse)
def request_blind_signature(
    payload: schemas.BlindSignRequest,
    db: Session = Depends(get_db),
    current_voter: models.Voter = Depends(get_current_voter),
):
    if not getattr(current_voter, "is_verified", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Voter account is not verified.",
        )

    if current_voter.has_claimed_token:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Blind-signed token has already been claimed for this voter.",
        )

    try:
        blinded_int = int(payload.blinded_token)
        sig_int = sign_blinded_value(blinded_int)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    current_voter.has_claimed_token = True
    db.add(current_voter)
    db.commit()

    params = get_blind_signing_public_params()
    return schemas.BlindSignResponse(
        blinded_signature=str(sig_int),
        n=str(params["n"]),
        e=int(params["e"]),
    )