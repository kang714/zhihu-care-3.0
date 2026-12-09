# -*- coding: utf-8 -*-
"""安全事件：查询 / 新增 / 状态流转 / 删除。"""
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_roles
from ..models import Event, User
from ..rbac import can_view_member, visible_member_ids
from ..schemas import EventIn, EventPatch
from ..serializers import event_to_dict
from ..services.fraud import level_of

router = APIRouter(prefix="/api/events", tags=["events"])


def _gen_id():
    return "e" + uuid.uuid4().hex[:10]


@router.get("")
def list_events(
    memberId: str | None = Query(None),
    type: str | None = Query(None),
    status: str | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ids = visible_member_ids(user, db)
    q = db.query(Event).filter(Event.member_id.in_(ids))
    if memberId:
        q = q.filter(Event.member_id == memberId)
    if type:
        q = q.filter(Event.type == type)
    if status:
        q = q.filter(Event.status == status)
    events = q.order_by(Event.ts.desc()).all()
    return {"events": [event_to_dict(e) for e in events]}


@router.post("")
def create_event(body: EventIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not can_view_member(user, body.member_id, db):
        raise HTTPException(403, "无权为该成员创建事件")
    e = Event(
        id=body.id or _gen_id(),
        ts=int(time.time() * 1000),
        type=body.type, title=body.title, score=body.score,
        level=body.level or level_of(body.score)["key"],
        status=body.status, desc=body.desc, location=body.location,
        member_id=body.member_id, agent_steps=body.agent_steps,
    )
    db.add(e)
    db.commit()
    db.refresh(e)
    return {"event": event_to_dict(e)}


@router.get("/{eid}")
def get_event(eid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e = db.query(Event).get(eid)
    if not e:
        raise HTTPException(404, "事件不存在")
    if not can_view_member(user, e.member_id, db):
        raise HTTPException(403, "无权查看该事件")
    return event_to_dict(e)


@router.patch("/{eid}")
def patch_event(eid: str, body: EventPatch, user: User = Depends(require_roles("admin", "family")), db: Session = Depends(get_db)):
    e = db.query(Event).get(eid)
    if not e:
        raise HTTPException(404, "事件不存在")
    if not can_view_member(user, e.member_id, db):
        raise HTTPException(403, "无权处置该事件")
    data = body.model_dump(exclude_none=True)
    if "status" in data and data["status"] not in ("pending", "processing", "done", "closed"):
        raise HTTPException(400, "非法状态")
    for k, v in data.items():
        setattr(e, k, v)
    if "score" in data:
        e.level = level_of(e.score)["key"]
    db.commit()
    db.refresh(e)
    return {"event": event_to_dict(e)}


@router.delete("/{eid}")
def delete_event(eid: str, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    e = db.query(Event).get(eid)
    if not e:
        raise HTTPException(404, "事件不存在")
    db.delete(e)
    db.commit()
    return {"ok": True}
