# -*- coding: utf-8 -*-
"""AI 能力：反诈分析 / 助手对话 / 个体画像。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Event, Member, User
from ..rbac import can_view_member
from ..schemas import AnalyzeIn, AssistantIn
from ..serializers import event_to_dict, member_to_dict
from ..services import assistant, fraud, profile

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.post("/fraud")
def analyze_fraud(body: AnalyzeIn, user: User = Depends(get_current_user)):
    return fraud.analyze_fraud(body.text)


@router.post("/assistant")
def assistant_reply(body: AssistantIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    name = ""
    if body.member_id:
        m = db.query(Member).get(body.member_id)
        name = m.name if m else ""
    return assistant.respond(body.text, name)


@router.get("/profile/{member_id}")
def get_profile(member_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not can_view_member(user, member_id, db):
        raise HTTPException(403, "无权查看该成员画像")
    m = db.query(Member).get(member_id)
    if not m:
        raise HTTPException(404, "成员不存在")
    events = [event_to_dict(e) for e in db.query(Event).filter(Event.member_id == member_id).all()]
    return profile.profile_factors(member_to_dict(m), events)
