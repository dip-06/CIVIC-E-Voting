import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import LedgerEntry
from ..paillier_tally import sum_ballots

PUBLIC_KEY_FILE = Path(__file__).resolve().parents[2] / "tally_public_key.json"

router = APIRouter(prefix="/tally", tags=["Tally (Stage 6)"])


def _load_public_config() -> dict:
    if not PUBLIC_KEY_FILE.exists():
        raise HTTPException(
            status_code=503,
            detail="Tally key not set up yet. Run: python scripts/setup_election_keys.py",
        )
    return json.loads(PUBLIC_KEY_FILE.read_text())


@router.get("/public-key")
def tally_public_key():
    """Voters encrypt their ballots with this key."""
    cfg = _load_public_config()
    return {
        "n_hex": cfg["n_hex"],
        "candidates": cfg["candidates"],
        "threshold": cfg["threshold"],
        "total_shares": cfg["total_shares"],
    }


@router.get("/encrypted-sum")
def encrypted_sum(db: Session = Depends(get_db)):
    cfg = _load_public_config()
    n = int(cfg["n_hex"], 16)
    entries = db.query(LedgerEntry).order_by(LedgerEntry.sequence.asc()).all()

    totals, counted, skipped = sum_ballots(
        n, len(cfg["candidates"]), [e.encrypted_ballot for e in entries]
    )
    return {
        "candidates": cfg["candidates"],
        "ballots_counted": counted,
        "ballots_skipped_malformed": skipped,
        "last_row_hash": entries[-1].row_hash if entries else None,
        "encrypted_totals_hex": [format(t, "x") for t in totals],
    }
