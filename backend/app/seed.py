# -*- coding: utf-8 -*-
"""初始化账号、成员档案、演示事件与示例设备。幂等：已存在则跳过。"""
import time
import uuid

from sqlalchemy.orm import Session

from .database import SessionLocal, init_db
from .models import Device, Event, Member, User
from .security import hash_password
from .services.fraud import level_of
from .services.seed_data import MEMBERS

# 默认账号（生产请务必修改，或通过环境变量/注册覆盖）
DEFAULT_ACCOUNTS = [
    {"username": "admin", "password": "admin123", "role": "admin", "name": "平台管理员"},
    {"username": "family", "password": "family123", "role": "family", "name": "王建国"},
    {"username": "elder", "password": "elder123", "role": "elder", "name": "王桂芳"},
]


def _seed_events() -> list[dict]:
    t = int(time.time() * 1000)
    m, h, d = 60_000, 3_600_000, 86_400_000

    def ev(**kw):
        kw.setdefault("level", level_of(kw.get("score", 0))["key"])
        return kw

    return [
        ev(ts=t - 8 * m, type="fraud", title="疑似“医保停用”诈骗短信", score=78, member_id="m1", status="pending",
           desc="识别到冒充社保/医保的钓鱼短信，含陌生链接，风险较高。", location="阳光家园 3栋 502",
           agent_steps=[
               {"name": "感知分析 Agent", "desc": "OCR 识别短信文本，提取“医保停用 / 点击链接 / 认证”等关键特征。", "tone": "primary"},
               {"name": "风险分析 Agent", "desc": "命中“冒充社保/医保”“钓鱼链接”两类诈骗模式。", "tone": "accent"},
               {"name": "决策 Agent", "desc": "结合用户画像（老人、易受骗人群），风险定为「高风险」。", "tone": "high"},
               {"name": "处置 Agent", "desc": "建议通知家属王建国，并引导到官方渠道核实。", "tone": "ok"},
           ]),
        ev(ts=t - 26 * m, type="motion", title="检测到疑似跌倒", score=46, member_id="m2", status="pending",
           desc="手机加速度计检测到短时剧烈冲击后静止，已进入二次确认。", location="梧桐里 8栋 301",
           agent_steps=[
               {"name": "感知分析 Agent", "desc": "加速度突变 + 之后 40 秒无位移，疑似跌倒。", "tone": "primary"},
               {"name": "决策 Agent", "desc": "先发起「二次确认」，暂不定级升级。", "tone": "focus"},
           ]),
        ev(ts=t - 1 * h, type="travel", title="陪行途中路线偏离", score=42, member_id="m1", status="processing",
           desc="前往社区医院途中偏离常用路线约 1.2 公里，AI 已确认用户安全。", location="朝阳路 / 公园东侧"),
        ev(ts=t - 5 * h, type="sos", title="用户主动触发 SOS", score=92, member_id="m4", status="done",
           desc="用户在康宁苑附近触发紧急求助，家属赵秀兰 6 分钟内响应，已确认安全。", location="康宁苑 2栋 楼下"),
        ev(ts=t - 1 * d, type="suspicious", title="收到陌生“中奖”信息", score=38, member_id="m3", status="done",
           desc="AI 识别为低风险营销信息，已提醒监护人注意。", location="阳光家园 3栋 502"),
        ev(ts=t - 2 * d, type="geofence", title="离开安全区域", score=55, member_id="m3", status="closed",
           desc="放学后离开设定安全区域 300 米，家属确认已接到孩子。", location="阳光家园 南门"),
        ev(ts=t - 4 * d, type="fraud", title="疑似“快递理赔”诈骗", score=71, member_id="m2", status="done",
           desc="识别到冒充客服退款诈骗，已通知外甥林建军。", location="梧桐里 8栋 301"),
        ev(ts=t - 5 * d, type="motion", title="长时间无活动", score=34, member_id="m1", status="closed",
           desc="午后长时间无传感器活动，家属电话确认在午休。", location="阳光家园 3栋 502"),
    ]


def run_seed(db: Session):
    # 账号
    users = {}
    for a in DEFAULT_ACCOUNTS:
        if not db.query(User).filter(User.username == a["username"]).first():
            db.add(User(username=a["username"], password_hash=hash_password(a["password"]),
                        role=a["role"], name=a["name"]))
    db.commit()
    for a in DEFAULT_ACCOUNTS:
        users[a["role"]] = db.query(User).filter(User.username == a["username"]).first()

    # 成员档案
    members = {}
    for data in MEMBERS:
        if db.query(Member).get(data["id"]):
            continue
        db.add(Member(
            id=data["id"], name=data["name"], role_type=data["role_type"],
            age=data["age"], sex=data["sex"], avatar=data.get("avatar", data["name"][:1]),
            phone=data["phone"], home=data["home"], pos=data["pos"],
            baseline=data["baseline"], permissions=data["permissions"],
            contacts=data["contacts"], safe_zone=data.get("safe_zone"),
            owner_id=users["elder"].id if data["id"] == "m1" else None,
        ))
    db.commit()

    # 家属关联所有成员
    family = users["family"]
    if family:
        for m in db.query(Member).all():
            if m not in family.members:
                family.members.append(m)
        db.commit()

    # 演示事件
    if db.query(Event).count() == 0:
        for e in _seed_events():
            db.add(Event(id="e" + uuid.uuid4().hex[:10], **e))
        db.commit()

    # 示例设备（手环，挂 m1）
    if db.query(Device).count() == 0:
        db.add(Device(member_id="m1", name="王桂芳的智能手环", device_type="手环",
                      device_key="demo-device-key-0001"))
        db.commit()


def seed_if_empty(db: Session):
    if db.query(User).count() == 0 or db.query(Member).count() == 0:
        run_seed(db)


def main():
    init_db()
    db = SessionLocal()
    try:
        run_seed(db)
        print("种子数据已初始化：")
        print("  管理员  admin / admin123")
        print("  家属    family / family123")
        print("  被守护  elder / elder123")
        print("  设备上报 Key：demo-device-key-0001")
    finally:
        db.close()


if __name__ == "__main__":
    main()
