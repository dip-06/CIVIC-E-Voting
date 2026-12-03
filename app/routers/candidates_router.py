import os
from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Candidate
from ..schemas import CandidateRegisterRequest, CandidateOut

router = APIRouter(prefix="/candidates", tags=["Candidates"])


def require_admin(x_admin_key: str = Header(default=None)):
    expected = os.environ.get("ADMIN_API_KEY")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="ADMIN_API_KEY is not configured on the server — admin endpoints are disabled.",
        )
    if not x_admin_key or x_admin_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing admin key")


@router.post("/register", response_model=CandidateOut)
def register_candidate(req: CandidateRegisterRequest, db: Session = Depends(get_db)):
    candidate = Candidate(name=req.name, manifesto=req.manifesto, is_approved=False)
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return candidate


@router.get("", response_model=list[CandidateOut])
def list_approved_candidates(db: Session = Depends(get_db)):
    return db.query(Candidate).filter(Candidate.is_approved == True).all()  # noqa: E712


@router.get("/pending", response_model=list[CandidateOut], dependencies=[Depends(require_admin)])
def list_pending_candidates(db: Session = Depends(get_db)):
    return db.query(Candidate).filter(Candidate.is_approved == False).all()  # noqa: E712


@router.post("/{candidate_id}/approve", response_model=CandidateOut, dependencies=[Depends(require_admin)])
def approve_candidate(candidate_id: int, db: Session = Depends(get_db)):
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate not found")
    candidate.is_approved = True
    db.commit()
    db.refresh(candidate)
    return candidate


@router.delete("/{candidate_id}", dependencies=[Depends(require_admin)])
def reject_or_remove_candidate(candidate_id: int, db: Session = Depends(get_db)):
    candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate not found")
    db.delete(candidate)
    db.commit()
    return {"detail": f"Candidate {candidate_id} removed"}