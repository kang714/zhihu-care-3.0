# -*- coding: utf-8 -*-
"""Pydantic 请求/响应模型。"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# ---------- 认证 ----------
class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    name: str = ""
    phone: str = ""
    role: str = "elder"  # 前台只允许注册 elder/family；admin 由种子创建
    role_type: Literal['老人','独居','儿童','残障'] = '老人'


class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    role: str
    name: str
    phone: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6, max_length=128)


# ---------- 成员 ----------
class MemberOut(BaseModel):
    id: str
    name: str
    role_type: str
    age: int
    sex: str
    avatar: str = ""
    phone: str
    home: str
    pos: dict
    baseline: dict
    permissions: dict
    contacts: list
    safe_zone: dict | None = None


class MemberIn(BaseModel):
    id: str | None = None
    name: str
    role_type: str = "老人"
    age: int = 0
    sex: str = ""
    avatar: str = ""
    phone: str = ""
    home: str = ""
    pos: dict = {}
    baseline: dict = {}
    permissions: dict = {}
    contacts: list = []
    safe_zone: dict | None = None


# ---------- 事件 ----------
class EventIn(BaseModel):
    id: str | None = None
    type: str = "suspicious"
    title: str = "事件"
    score: int = 0
    level: str | None = None
    status: str = "pending"
    desc: str = ""
    location: str = ""
    member_id: str
    agent_steps: list = []


class EventPatch(BaseModel):
    status: str | None = None
    score: int | None = None
    title: str | None = None
    desc: str | None = None
    location: str | None = None


class EventOut(BaseModel):
    id: str
    ts: int
    type: str
    title: str
    score: int
    level: str
    status: str
    desc: str
    location: str
    member_id: str
    agent_steps: list


# ---------- 设备 ----------
class DeviceIn(BaseModel):
    member_id: str
    name: str = "设备"
    device_type: str = "手环"


class DeviceReport(BaseModel):
    kind: str  # fall / motion / geofence / heartrate / button
    value: str | int | float | None = None
    location: str = ""
    note: str = ""


# ---------- AI ----------
class AnalyzeIn(BaseModel):
    text: str


class AssistantIn(BaseModel):
    text: str
    member_id: str | None = None
