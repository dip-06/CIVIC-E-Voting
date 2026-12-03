from pydantic import BaseModel, EmailStr
from typing import Optional, List


class RegisterRequest(BaseModel):
    email: EmailStr


class VerifyOTPRequest(BaseModel):
    email: EmailStr
    code: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CastVoteRequest(BaseModel):
    encrypted_ballot: str


class TokenRequest(BaseModel):
    blinded_token_hex: str


class TokenIssueResponse(BaseModel):
    blind_signature_hex: str  # unblind this client-side with r^-1 mod n
    n_hex: str                # signing-key modulus, so the client can unblind without a second request
    e: int                    # signing-key public exponent


class CastAnonymousVoteRequest(BaseModel):
    token: str           # the voter's own plaintext token, never seen by the server before now
    signature_hex: str   # the unblinded signature on H(token), hex-encoded
    encrypted_ballot: str


class LedgerEntryOut(BaseModel):
    sequence: int
    encrypted_ballot: str
    previous_hash: str
    row_hash: str

    class Config:
        from_attributes = True


class MerkleRootOut(BaseModel):
    up_to_sequence: int
    merkle_root: str


class VerifyResult(BaseModel):
    chain_intact: bool
    recomputed_root: str
    last_published_root: Optional[str]
    last_published_matches: Optional[bool]
    total_votes: int

class CandidateRegisterRequest(BaseModel):
    name: str
    manifesto: Optional[str] = None


class CandidateOut(BaseModel):
    id: int
    name: str
    manifesto: Optional[str]
    is_approved: bool

    class Config:
        from_attributes = True