"""
CIVIC portal API: profiles, candidate registration, election status, results.

Login reuses your existing /auth/register + /auth/verify-otp (email OTP -> JWT).
Privacy rule: nothing here ever links a voter to a ballot. A voter's receipt
lives only in their own browser.
"""
import datetime
import json
import os
import secrets
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import get_current_voter
from ..database import get_db
from ..models import LedgerEntry
from ..portal_models import CandidateProfile, PortalSetting, PublishedResult, VoterProfile

KEY_FILE = Path(__file__).resolve().parents[2] / "tally_public_key.json"
router = APIRouter(prefix="/portal", tags=["CIVIC portal"])


class ProfileIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=80)
    dob: datetime.date


class CandidateIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    party: str = Field(min_length=2, max_length=60)
    manifesto: str = Field(min_length=20, max_length=1500)


class ResultItem(BaseModel):
    name: str
    count: int = Field(ge=0)


class ResultsIn(BaseModel):
    ballots_counted: int = Field(ge=0)
    results: List[ResultItem]


def _ballot_names():
    return json.loads(KEY_FILE.read_text())["candidates"] if KEY_FILE.exists() else None


def _nominations_switch_on(db: Session) -> bool:
    row = db.query(PortalSetting).filter_by(key="nominations_open").first()
    return row is None or row.value == "1"


def _cand(c):
    return {"id": c.id, "name": c.name, "party": c.party, "manifesto": c.manifesto}


def _admins():
    """ADMIN_ACCOUNTS="admin@example.edu=Election Administrator,other@x.edu=Name" -> {email: name}"""
    out = {}
    for part in os.environ.get("ADMIN_ACCOUNTS", "").split(","):
        if "=" in part:
            e, n = part.split("=", 1)
            out[e.strip().lower()] = n.strip()
    return out


def admin_user(voter=Depends(get_current_voter)):
    if voter.email.lower() not in _admins():
        raise HTTPException(403, "This account is not an authorised administrator")
    return voter


def require_admin(x_admin_key: str = Header(default=None)):
    expected = os.environ.get("ADMIN_API_KEY")
    if not expected:
        raise HTTPException(503, "ADMIN_API_KEY is not set on the server")
    if not x_admin_key or not secrets.compare_digest(x_admin_key, expected):
        raise HTTPException(401, "Invalid admin key")


@router.get("/status")
def status(db: Session = Depends(get_db)):
    ballot_ready = KEY_FILE.exists()
    return {
        "nominations_open": (not ballot_ready) and _nominations_switch_on(db),
        "ballot_ready": ballot_ready,
        "results_published": db.query(PublishedResult).count() > 0,
        "candidates": db.query(CandidateProfile).count(),
    }


@router.get("/candidates")
def candidates(db: Session = Depends(get_db)):
    return [_cand(c) for c in db.query(CandidateProfile).order_by(CandidateProfile.id)]


@router.get("/candidate-names")
def candidate_names(db: Session = Depends(get_db)):
    """Comma-joined names, for: setup_election_keys.py --candidates <this>"""
    return ",".join(c.name for c in db.query(CandidateProfile).order_by(CandidateProfile.id))


@router.get("/me")
def me(voter=Depends(get_current_voter), db: Session = Depends(get_db)):
    p = db.query(VoterProfile).filter_by(email=voter.email).first()
    c = db.query(CandidateProfile).filter_by(email=voter.email).first()
    return {
        "email": voter.email,
        "has_claimed_token": bool(voter.has_claimed_token),
        "is_admin": voter.email.lower() in _admins(),
        "admin_name": _admins().get(voter.email.lower()),
        "profile": {"full_name": p.full_name, "dob": p.dob.isoformat()} if p else None,
        "candidate": _cand(c) if c else None,
    }


@router.post("/voter-profile")
def save_profile(req: ProfileIn, voter=Depends(get_current_voter), db: Session = Depends(get_db)):
    if req.dob > datetime.date.today() or req.dob.year < 1900:
        raise HTTPException(422, "Enter a valid date of birth")
    if db.query(VoterProfile).filter_by(email=voter.email).first():
        raise HTTPException(409, "Profile already registered")
    db.add(VoterProfile(email=voter.email, full_name=req.full_name.strip(), dob=req.dob))
    db.commit()
    return {"detail": "registered"}


@router.post("/candidate-profile")
def register_candidate(req: CandidateIn, voter=Depends(get_current_voter), db: Session = Depends(get_db)):
    if KEY_FILE.exists():
        raise HTTPException(403, "Nominations are closed: the ballot has been finalised")
    if not _nominations_switch_on(db):
        raise HTTPException(403, "Nominations are currently closed by the administrator")
    if db.query(CandidateProfile).filter_by(email=voter.email).first():
        raise HTTPException(409, "You have already registered as a candidate")
    if db.query(CandidateProfile).filter(func.lower(CandidateProfile.name) == req.name.strip().lower()).first():
        raise HTTPException(409, "A candidate with this name already exists")
    c = CandidateProfile(email=voter.email, name=req.name.strip(), party=req.party.strip(), manifesto=req.manifesto.strip())
    db.add(c)
    db.commit()
    db.refresh(c)
    return _cand(c)


@router.delete("/candidates/{cid}", dependencies=[Depends(require_admin)])
def remove_candidate(cid: int, db: Session = Depends(get_db)):
    if KEY_FILE.exists():
        raise HTTPException(403, "Ballot already finalised")
    c = db.query(CandidateProfile).filter_by(id=cid).first()
    if not c:
        raise HTTPException(404, "Not found")
    db.delete(c)
    db.commit()
    return {"detail": "removed"}


@router.get("/results")
def get_results(db: Session = Depends(get_db)):
    r = db.query(PublishedResult).first()
    if not r:
        return {"published": False}
    return {**json.loads(r.data), "published": True, "published_at": r.published_at.isoformat()}


def _store_results(req: ResultsIn, db: Session):
    names = _ballot_names()
    if names is None or sorted(i.name for i in req.results) != sorted(names):
        raise HTTPException(422, "Result names must match the finalised ballot exactly")
    data = json.dumps({"ballots_counted": req.ballots_counted, "results": [i.model_dump() for i in req.results]})
    row = db.query(PublishedResult).first()
    if row:
        row.data, row.published_at = data, datetime.datetime.utcnow()
    else:
        db.add(PublishedResult(id=1, data=data))
    db.commit()
    return {"detail": "published"}


@router.post("/results", dependencies=[Depends(require_admin)])
def publish_results(req: ResultsIn, db: Session = Depends(get_db)):
    """Script path (committee_decrypt.py --publish), authenticated by X-Admin-Key."""
    return _store_results(req, db)


@router.post("/admin/results")
def admin_publish_results(req: ResultsIn, voter=Depends(admin_user), db: Session = Depends(get_db)):
    """Portal path: a logged-in administrator publishes the tally."""
    return _store_results(req, db)


class FinalizeIn(BaseModel):
    n_hex: str
    threshold: int = Field(ge=2, le=9)
    total_shares: int = Field(ge=2, le=9)


@router.post("/admin/finalize")
def finalize_ballot(req: FinalizeIn, voter=Depends(admin_user), db: Session = Depends(get_db)):
    """Close nominations. The admin's browser generated the Paillier key and keeps the
    secret shares; the server only receives and stores the PUBLIC key."""
    if KEY_FILE.exists():
        raise HTTPException(409, "The ballot is already finalised")
    if req.threshold > req.total_shares:
        raise HTTPException(422, "Threshold cannot exceed the number of shares")
    names = [c.name for c in db.query(CandidateProfile).order_by(CandidateProfile.id)]
    if len(names) < 2:
        raise HTTPException(422, "At least 2 candidates must be registered")
    try:
        n = int(req.n_hex, 16)
    except ValueError:
        raise HTTPException(422, "Invalid public key")
    if not 2000 <= n.bit_length() <= 4200 or n % 2 == 0:
        raise HTTPException(422, "Invalid public key")
    KEY_FILE.write_text(json.dumps(
        {"n_hex": req.n_hex.lower(), "candidates": names, "threshold": req.threshold, "total_shares": req.total_shares}, indent=2))
    return {"candidates": names}


@router.post("/admin/reopen")
def reopen_nominations(voter=Depends(admin_user), db: Session = Depends(get_db)):
    """Undo finalising, but only while no ballot has been cast."""
    if not KEY_FILE.exists():
        raise HTTPException(409, "Nominations are already open")
    if db.query(LedgerEntry).count() > 0:
        raise HTTPException(409, "Ballots have already been cast; nominations cannot be reopened")
    KEY_FILE.unlink()
    return {"detail": "reopened"}


class NominationsIn(BaseModel):
    open: bool


@router.post("/admin/nominations")
def set_nominations(req: NominationsIn, voter=Depends(admin_user), db: Session = Depends(get_db)):
    """Turn candidate registration on or off."""
    if KEY_FILE.exists():
        raise HTTPException(409, "The ballot is already finalised, so nominations are permanently closed")
    row = db.query(PortalSetting).filter_by(key="nominations_open").first()
    if row:
        row.value = "1" if req.open else "0"
    else:
        db.add(PortalSetting(key="nominations_open", value="1" if req.open else "0"))
    db.commit()
    return {"nominations_open": req.open}
