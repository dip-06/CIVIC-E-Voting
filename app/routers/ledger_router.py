import os
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from .. import models
from ..schemas import LedgerEntryOut, MerkleRootOut, VerifyResult
from ..crypto_utils import row_hash, merkle_root, GENESIS_HASH, get_election_public_key_pem
from ..anchor_utils import anchor_merkle_root_github

router = APIRouter(prefix="/ledger", tags=["Ledger"])


@router.get("/election-public-key")
def election_public_key():
    return {"public_key_pem": get_election_public_key_pem()}


@router.get("/entries", response_model=list[LedgerEntryOut])
def list_entries(db: Session = Depends(get_db)):
    return db.query(models.LedgerEntry).order_by(models.LedgerEntry.sequence.asc()).all()


@router.get("/merkle-root", response_model=MerkleRootOut)
def current_merkle_root(db: Session = Depends(get_db)):
    entries = db.query(models.LedgerEntry).order_by(models.LedgerEntry.sequence.asc()).all()
    hashes = [e.row_hash for e in entries]
    return MerkleRootOut(up_to_sequence=len(entries) - 1 if entries else -1, merkle_root=merkle_root(hashes))


@router.post("/publish-root")
def publish_merkle_root(db: Session = Depends(get_db)):
    entries = db.query(models.LedgerEntry).order_by(models.LedgerEntry.sequence.asc()).all()
    if not entries:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot publish Merkle root for an empty ledger.",
        )

    row_hashes = [e.row_hash for e in entries]
    root = merkle_root(row_hashes)

    published = models.PublishedRoot(up_to_sequence=len(entries) - 1, merkle_root=root)
    db.add(published)
    db.commit()
    db.refresh(published)

    provider = os.getenv("ANCHOR_PROVIDER", "").strip().lower()
    external_anchor = None
    if provider == "github":
        try:
            external_anchor = anchor_merkle_root_github(merkle_root=root, entry_count=len(entries))
            published.external_reference = external_anchor
            db.commit()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Root saved in DB, but GitHub anchoring failed: {exc}",
            ) from exc

    return {
        "published_root_id": published.id,
        "up_to_sequence": published.up_to_sequence,
        "merkle_root": root,
        "entry_count": len(entries),
        "external_anchor": external_anchor,
    }


@router.get("/verify", response_model=VerifyResult)
def verify_chain(db: Session = Depends(get_db)):
    entries = db.query(models.LedgerEntry).order_by(models.LedgerEntry.sequence.asc()).all()

    chain_intact = True
    previous_hash = GENESIS_HASH
    for e in entries:
        if e.previous_hash != previous_hash:
            chain_intact = False
            break
        expected = row_hash(e.encrypted_ballot, e.previous_hash)
        if expected != e.row_hash:
            chain_intact = False
            break
        previous_hash = e.row_hash

    recomputed_root = merkle_root([e.row_hash for e in entries])

    last_published = db.query(models.PublishedRoot).order_by(models.PublishedRoot.id.desc()).first()
    last_published_root = last_published.merkle_root if last_published else None
    last_published_matches = (
        (last_published_root == recomputed_root) if last_published is not None else None
    )

    return VerifyResult(
        chain_intact=chain_intact,
        recomputed_root=recomputed_root,
        last_published_root=last_published_root,
        last_published_matches=last_published_matches,
        total_votes=len(entries),
    )