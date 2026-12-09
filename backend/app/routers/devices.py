# -*- coding: utf-8 -*-
"""设备管理 + 真实传感器数据上报。"""
import secrets
import time
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_roles
from ..models import Device, Event, Member, User
from ..schemas import DeviceIn, DeviceReport
from ..serializers import event_to_dict
from ..services.fraud import level_of

router = APIRouter(prefix="/api", tags=["devices"])

# 上报类型 → 事件映射（kind, type, score, title 模板）
REPORT_MAP = {
    "fall": ("motion", 88, "检测到疑似跌倒"),
    "motion": ("motion", 46, "检测到异常运动"),
    "geofence": ("geofence", 55, "离开安全区域"),
    "heartrate": ("motion", 40, "心率异常提醒"),
    "button": ("sos", 92, "紧急按钮触发"),
}


def _device_to_dict(d):
    return {
        "id": d.id, "memberId": d.member_id, "name": d.name,
        "deviceType": d.device_type, "deviceKey": d.device_key,
        "active": d.active,
        "lastSeen": d.last_seen.isoformat() if d.last_seen else None,
    }


def get_device(x_device_key: str | None = Header(None), db: Session = Depends(get_db)) -> Device:
    if not x_device_key:
        raise HTTPException(401, "缺少设备凭证 X-Device-Key")
    d = db.query(Device).filter(Device.device_key == x_device_key, Device.active == True).first()
    if not d:
        raise HTTPException(401, "设备凭证无效")
    return d


@router.get("/devices")
def list_devices(user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    devices = db.query(Device).all()
    return {"devices": [_device_to_dict(d) for d in devices]}


@router.post("/devices")
def register_device(body: DeviceIn, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    if not db.query(Member).get(body.member_id):
        raise HTTPException(404, "成员不存在")
    d = Device(
        member_id=body.member_id, name=body.name, device_type=body.device_type,
        device_key=secrets.token_hex(16),
    )
    db.add(d)
    db.commit()
    db.refresh(d)
    return _device_to_dict(d)


@router.delete("/devices/{did}")
def delete_device(did: int, user: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    d = db.query(Device).get(did)
    if not d:
        raise HTTPException(404, "设备不存在")
    db.delete(d)
    db.commit()
    return {"ok": True}


@router.post("/device/report")
def device_report(body: DeviceReport, device: Device = Depends(get_device), db: Session = Depends(get_db)):
    device.last_seen = datetime.now(timezone.utc)
    db.commit()

    kind = REPORT_MAP.get(body.kind)
    if not kind:
        raise HTTPException(400, "未知上报类型")
    etype, score, title = kind
    member = db.query(Member).get(device.member_id)
    home = member.home if member else ""

    e = Event(
        id="e" + uuid.uuid4().hex[:10],
        ts=int(time.time() * 1000),
        type=etype, title=title, score=score,
        level=level_of(score)["key"], status="pending",
        desc=body.note or ("设备「%s」上报：%s" % (device.name, title)),
        location=body.location or home,
        member_id=device.member_id,
        agent_steps=[
            {"name": "感知分析 Agent", "tone": "primary",
             "desc": "设备「%s」实时上报 %s 信号。" % (device.name, body.kind)},
            {"name": "决策 Agent", "tone": "high" if score >= 70 else "focus",
             "desc": "综合得分 %d，定为「%s」。" % (score, level_of(score)["label"])},
            {"name": "处置 Agent", "tone": "ok", "desc": "已生成事件，等待家属确认。"},
        ],
    )
    db.add(e)
    db.commit()
    db.refresh(e)
    return {"event": event_to_dict(e)}
