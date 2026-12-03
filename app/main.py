from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, engine
from .routers import auth_router, votes_router, ledger_router, tokens_router, tally_router, candidates_router, portal_router
from .crypto_utils import ensure_election_keypair
from .blind_signature import ensure_signing_keypair

from pathlib import Path
from fastapi.staticfiles import StaticFiles

Base.metadata.create_all(bind=engine)
ensure_election_keypair()
ensure_signing_keypair()

app = FastAPI(
    title="Secure E-Voting Platform API",
    description=(
        "Backend-only scaffold, Stages 1-5: OTP auth, hash-chained "
        "tamper-evident ledger, an election keypair for client-side ballot "
        "encryption, and RSA blind-signature anonymous voting tokens. No "
        "frontend required to test this — use the interactive docs at "
        "/docs, or scripts/demo_voter_flow.py for the full anonymous flow. "
        "See README.md for which stages (homomorphic tallying) are still "
        "intentionally not built yet."
    ),
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(tokens_router.router)
app.include_router(votes_router.router)
app.include_router(ledger_router.router)
app.include_router(tally_router.router)
app.include_router(candidates_router.router)
app.include_router(portal_router.router)
app.mount("/ui", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend", html=True), name="frontend")


@app.get("/")
def root():
    return {"status": "ok", "docs": "/docs"}