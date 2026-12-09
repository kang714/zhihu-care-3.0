# -*- coding: utf-8 -*-
"""把 ORM 对象序列化成前端约定的 JSON 结构（字段名与 frontend/js 对齐）。"""


def member_to_dict(m) -> dict:
    return {
        "id": m.id,
        "name": m.name,
        "role": m.role_type,          # 前端用 role 表示 老人/独居/儿童/残障
        "age": m.age,
        "sex": m.sex,
        "avatar": m.avatar,
        "phone": m.phone,
        "home": m.home,
        "pos": m.pos or {"x": 50, "y": 50},
        "baseline": m.baseline or {},
        "permissions": m.permissions or {"location": True, "events": True, "travel": True, "audio": False},
        "contacts": m.contacts or [],
        "safeZone": m.safe_zone,
    }


def event_to_dict(e) -> dict:
    return {
        "id": e.id,
        "ts": e.ts,
        "type": e.type,
        "title": e.title,
        "score": e.score,
        "level": e.level,
        "status": e.status,
        "desc": e.desc,
        "location": e.location,
        "memberId": e.member_id,
        "agentSteps": e.agent_steps or [],
    }
