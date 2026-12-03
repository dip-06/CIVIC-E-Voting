from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/election", tags=["Election"])


def _is_election_open(election: models.Election, now: datetime) -> bool:
    starts_at = election.starts_at
    ends_at = election.ends_at

    if starts_at.tzinfo is None:
        starts_at = starts_at.replace(tzinfo=timezone.utc)
    if ends_at.tzinfo is None:
        ends_at = ends_at.replace(tzinfo=timezone.utc)

    return bool(election.is_active and starts_at <= now <= ends_at)


@router.post("", response_model=schemas.ElectionCandidatesResponse, status_code=status.HTTP_201_CREATED)
def create_election(payload: schemas.ElectionCreate, db: Session = Depends(get_db)):
    if payload.ends_at <= payload.starts_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ends_at must be after starts_at.",
        )

    election = models.Election(
        title=payload.title,
        description=payload.description,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        is_active=payload.is_active,
    )
    db.add(election)
    db.flush()

    for cand in payload.candidates:
        db.add(
            models.Candidate(
                election_id=election.id,
                name=cand.name,
                party_or_affiliation=cand.party_or_affiliation,
                manifesto=cand.manifesto,
            )
        )

    db.commit()
    db.refresh(election)

    now = datetime.now(timezone.utc)
    return schemas.ElectionCandidatesResponse(
        election_id=election.id,
        title=election.title,
        description=election.description,
        starts_at=election.starts_at,
        ends_at=election.ends_at,
        is_active=election.is_active,
        is_open_now=_is_election_open(election, now),
        candidates=election.candidates,
    )


@router.get("/candidates", response_model=schemas.ElectionCandidatesResponse)
def get_election_candidates(db: Session = Depends(get_db)):
    election = (
        db.query(models.Election)
        .filter(models.Election.is_active.is_(True))
        .order_by(models.Election.id.desc())
        .first()
    )
    if not election:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active election configured.",
        )

    candidates = (
        db.query(models.Candidate)
        .filter(models.Candidate.election_id == election.id)
        .order_by(models.Candidate.id.asc())
        .all()
    )

    now = datetime.now(timezone.utc)
    return schemas.ElectionCandidatesResponse(
        election_id=election.id,
        title=election.title,
        description=election.description,
        starts_at=election.starts_at,
        ends_at=election.ends_at,
        is_active=election.is_active,
        is_open_now=_is_election_open(election, now),
        candidates=candidates,
    )