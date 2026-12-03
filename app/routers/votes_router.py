import hashlib
import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Voter, LedgerEntry, SpentToken
from ..schemas import CastVoteRequest, CastAnonymousVoteRequest, LedgerEntryOut
from ..auth import get_current_voter
from ..crypto_utils import row_hash, GENESIS_HASH
from ..blind_signature import verify_signature

router = APIRouter(prefix="/votes", tags=["votes"])


def _append_to_ledger(db: Session, encrypted_ballot: str) -> LedgerEntry:
    last_entry = db.query(LedgerEntry).order_by(LedgerEntry.sequence.desc()).first()
    previous_hash = last_entry.row_hash if last_entry else GENESIS_HASH
    sequence = (last_entry.sequence + 1) if last_entry else 0

    new_hash = row_hash(encrypted_ballot, previous_hash)
    entry = LedgerEntry(
        sequence=sequence,
        encrypted_ballot=encrypted_ballot,
        previous_hash=previous_hash,
        row_hash=new_hash,
    )
    db.add(entry)
    return entry


@router.post("/cast", response_model=LedgerEntryOut)
def cast_vote(
    req: CastVoteRequest,
    db: Session = Depends(get_db),
    voter: Voter = Depends(get_current_voter),
):
    if not voter.is_verified:
        raise HTTPException(status_code=403, detail="Voter not verified")
    if voter.has_voted:
        raise HTTPException(status_code=409, detail="This voter has already cast a vote")

    entry = _append_to_ledger(db, req.encrypted_ballot)
    voter.has_voted = True
    db.commit()
    db.refresh(entry)
    return entry


@router.post("/cast-anonymous", response_model=LedgerEntryOut)
def cast_vote_anonymous(req: CastAnonymousVoteRequest, db: Session = Depends(get_db)):
    try:
        signature = int(req.signature_hex, 16)
    except ValueError:
        raise HTTPException(status_code=400, detail="signature_hex must be a hex-encoded integer")

    if not verify_signature(req.token, signature):
        raise HTTPException(status_code=401, detail="Invalid or unrecognized token signature")

    token_hash = hashlib.sha256(req.token.encode()).hexdigest()
    if db.query(SpentToken).filter(SpentToken.token_hash == token_hash).first():
        raise HTTPException(status_code=409, detail="This token has already been used to cast a vote")

    entry = _append_to_ledger(db, req.encrypted_ballot)
    db.add(SpentToken(token_hash=token_hash, spent_at=datetime.datetime.utcnow()))
    db.commit()
    db.refresh(entry)
    return entry