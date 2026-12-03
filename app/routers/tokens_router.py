import hashlib
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Voter
from ..schemas import TokenRequest, TokenIssueResponse
from ..auth import get_current_voter
from ..blind_signature import blind_sign, get_signing_public_numbers, get_signing_public_key_pem

router = APIRouter(prefix="/tokens", tags=["Tokens (Stage 5)"])


@router.get("/signing-public-key")
def signing_public_key():
    n, e = get_signing_public_numbers()
    return {"n_hex": format(n, "x"), "e": e, "public_key_pem": get_signing_public_key_pem()}


@router.post("/request", response_model=TokenIssueResponse)
def request_token(
    req: TokenRequest,
    db: Session = Depends(get_db),
    voter: Voter = Depends(get_current_voter),
):
    
    if not voter.is_verified:
        raise HTTPException(status_code=403, detail="Voter not verified")
    if voter.has_claimed_token:
        raise HTTPException(status_code=409, detail="This voter has already claimed a voting token")

    try:
        blinded_value = int(req.blinded_token_hex, 16)
    except ValueError:
        raise HTTPException(status_code=400, detail="blinded_token_hex must be a hex-encoded integer")

    try:
        blind_signature = blind_sign(blinded_value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    voter.has_claimed_token = True
    voter.token_hash = hashlib.sha256(req.blinded_token_hex.encode()).hexdigest()
    db.commit()

    n, e = get_signing_public_numbers()
    return TokenIssueResponse(
        blind_signature_hex=format(blind_signature, "x"),
        n_hex=format(n, "x"),
        e=e,
    )