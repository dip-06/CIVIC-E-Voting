
import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from .database import Base


class Voter(Base):
    __tablename__ = "voters"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    is_verified = Column(Boolean, default=False)       # OTP confirmed
    has_claimed_token = Column(Boolean, default=False, nullable=False)
    token_hash = Column(String(64), index=True, nullable=True, unique=True)
    has_voted = Column(Boolean, default=False)          # one-person-one-vote guard (legacy /votes/cast path only)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    used_at = Column(DateTime(timezone=True), nullable=True)  # set when a token is actually spent, not at creation


class OTPCode(Base):
    __tablename__ = "otp_codes"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, index=True, nullable=False)
    code = Column(String, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)


class LedgerEntry(Base):
    
    __tablename__ = "ledger_entries"

    id = Column(Integer, primary_key=True, index=True)
    sequence = Column(Integer, unique=True, nullable=False)   # 0, 1, 2, ...
    encrypted_ballot = Column(Text, nullable=False)           # base64 ciphertext, opaque to server
    previous_hash = Column(String, nullable=False)
    row_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class SpentToken(Base):
    __tablename__ = "spent_tokens"

    id = Column(Integer, primary_key=True, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    spent_at = Column(DateTime, default=datetime.datetime.utcnow)


class PublishedRoot(Base):
    __tablename__ = "published_roots"

    id = Column(Integer, primary_key=True, index=True)
    up_to_sequence = Column(Integer, nullable=False)
    merkle_root = Column(String, nullable=False)
    published_at = Column(DateTime, default=datetime.datetime.utcnow)
    external_reference = Column(String, nullable=True)  # e.g. a GitHub commit SHA or tx hash

class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    manifesto = Column(Text, nullable=True)
    is_approved = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)