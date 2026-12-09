# -*- coding: utf-8 -*-
"""ORM 数据模型。"""
from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, DateTime, ForeignKey, Integer, BigInteger, String,
                        Table, Column)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


# 家属 ↔ 被守护成员 多对多（含关系称谓）
user_member = Table(
    "user_member",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("member_id", String, ForeignKey("members.id", ondelete="CASCADE"), primary_key=True),
    Column("relation", String, default="家属"),
)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="elder", index=True)  # elder/family/admin
    name: Mapped[str] = mapped_column(String(64), default="")
    phone: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    members: Mapped[list["Member"]] = relationship(
        secondary=user_member, back_populates="watchers", lazy="selectin"
    )


class Member(Base):
    __tablename__ = "members"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    role_type: Mapped[str] = mapped_column(String(16), default="老人")  # 老人/独居/儿童/残障
    age: Mapped[int] = mapped_column(Integer, default=0)
    sex: Mapped[str] = mapped_column(String(8), default="")
    phone: Mapped[str] = mapped_column(String(32), default="")
    avatar: Mapped[str] = mapped_column(String(8), default="")
    home: Mapped[str] = mapped_column(String(128), default="")
    pos: Mapped[dict] = mapped_column(JSON, default=dict)
    baseline: Mapped[dict] = mapped_column(JSON, default=dict)
    permissions: Mapped[dict] = mapped_column(JSON, default=dict)
    contacts: Mapped[list] = mapped_column(JSON, default=list)
    safe_zone: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    watchers: Mapped[list[User]] = relationship(
        secondary=user_member, back_populates="members", lazy="selectin"
    )
    devices: Mapped[list["Device"]] = relationship(back_populates="member", lazy="selectin")


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    member_id: Mapped[str] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64), default="设备")
    device_type: Mapped[str] = mapped_column(String(32), default="手环")  # 手环/摄像头/门磁/手机
    device_key: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    member: Mapped[Member] = relationship(back_populates="devices")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    ts: Mapped[int] = mapped_column(BigInteger, index=True)  # 毫秒时间戳
    type: Mapped[str] = mapped_column(String(24), index=True)  # fraud/travel/motion/sos/suspicious/geofence
    title: Mapped[str] = mapped_column(String(128), default="事件")
    score: Mapped[int] = mapped_column(Integer, default=0)
    level: Mapped[str] = mapped_column(String(16), index=True, default="normal")
    status: Mapped[str] = mapped_column(String(16), index=True, default="pending")
    desc: Mapped[str] = mapped_column(String(512), default="")
    location: Mapped[str] = mapped_column(String(128), default="")
    member_id: Mapped[str] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"), index=True)
    agent_steps: Mapped[list] = mapped_column(JSON, default=list)

    member: Mapped[Member] = relationship(lazy="selectin")
