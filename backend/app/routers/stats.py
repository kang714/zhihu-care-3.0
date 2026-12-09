# -*- coding: utf-8 -*-
"""驾驶舱统计。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Event, Member, User
from ..rbac import visible_member_ids

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("")
def stats(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ids = visible_member_ids(user, db)
    events = db.query(Event).filter(Event.member_id.in_(ids)).all()

    out = {
        "total": len(events),
        "members": len(ids),
        "pending": 0, "processing": 0, "done": 0, "closed": 0,
        "normal": 0, "focus": 0, "high": 0, "urgent": 0,
        "byType": {}, "byMember": {},
    }
    for e in events:
        st = e.status
        if st in ("pending", "processing", "done", "closed"):
            out[st] += 1
        lv = e.level
        if lv in ("normal", "focus", "high", "urgent"):
            out[lv] += 1
        out["byType"][e.type] = out["byType"].get(e.type, 0) + 1
        out["byMember"][e.member_id] = out["byMember"].get(e.member_id, 0) + 1
    return out
