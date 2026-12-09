from sqlalchemy import String, Integer, BigInteger, JSON
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base


class CareState(Base):
    __tablename__ = 'care_states'
    member_id: Mapped[str] = mapped_column(String, primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)


class EventDetail(Base):
    __tablename__ = 'event_details'
    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)


class Audit(Base):
    __tablename__ = 'care_audit'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[int] = mapped_column(BigInteger)
    member_id: Mapped[str] = mapped_column(String, index=True)
    actor: Mapped[str] = mapped_column(String)
    action: Mapped[str] = mapped_column(String)


class Notice(Base):
    __tablename__ = 'care_notices'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    member_id: Mapped[str] = mapped_column(String)
    event_id: Mapped[str] = mapped_column(String)
    ts: Mapped[int] = mapped_column(BigInteger)
    text: Mapped[str] = mapped_column(String)
