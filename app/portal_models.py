"""Tables for the CIVIC portal: voter profiles, candidate profiles, published results."""
import datetime
from sqlalchemy import Column, Integer, String, Text, Date, DateTime
from .database import Base


class VoterProfile(Base):
    __tablename__ = "voter_profiles"
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, nullable=False)
    dob = Column(Date, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, unique=True, nullable=False)
    party = Column(String, nullable=False)
    manifesto = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class PublishedResult(Base):
    __tablename__ = "published_results"
    id = Column(Integer, primary_key=True)  # always 1: one election
    data = Column(Text, nullable=False)     # JSON
    published_at = Column(DateTime, default=datetime.datetime.utcnow)


class PortalSetting(Base):
    """Small key/value store, e.g. whether candidate nominations are switched on."""
    __tablename__ = "portal_settings"
    key = Column(String, primary_key=True)
    value = Column(String, nullable=False)
