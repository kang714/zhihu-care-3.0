# -*- coding: utf-8 -*-
"""个体安全画像：Risk = f(V,A,L,B,T,H)，判断「是否偏离个人基线」。"""
from datetime import datetime, timezone


def _age_days(ts: int) -> int:
    now = datetime.now(timezone.utc)
    return (int(now.timestamp() * 1000) - ts) / 86_400_000


def profile_factors(member: dict, events: list[dict]) -> dict:
    labels = ["V 视觉", "A 声音", "L 位置", "B 行为", "T 时间", "H 历史"]
    bl = member.get("baseline") or {"nightOut": "rare", "moveRange": 15, "reply": "normal"}
    night = bl.get("nightOut", "rare")
    base = [22, 18, 26, 20, (12 if night == "never" else 46 if night == "often" else 26), 30]
    cur = list(base)
    notes = []

    def bump(i, amt, why, deviated):
        cur[i] = min(96, cur[i] + amt)
        notes.append({"factor": labels[i], "text": why, "deviated": deviated})

    for e in events:
        if _age_days(e.get("ts", 0)) > 3:
            continue
        t = e.get("type")
        if t in ("fraud", "suspicious"):
            bump(0, 30, "近期有可疑信息/诈骗内容，视觉维度上升。", True)
        if t == "sos":
            bump(1, 40, "有主动语音/紧急求助记录。", True)
        if t in ("travel", "geofence"):
            bump(2, 32, "位置轨迹出现偏离或越界。", True)
        if t == "motion":
            bump(3, 26, "有异常运动/疑似跌倒记录。", True)
        if e.get("score", 0) >= 70:
            bump(5, 22, "近期出现过高风险事件，历史维度上调。", True)

    deviated = any(n["deviated"] for n in notes)
    return {"labels": labels, "current": cur, "baseline": base, "notes": notes,
            "deviated": deviated}
