# -*- coding: utf-8 -*-
"""AI 助手应答：内置规则为主，未命中时尝试大模型兜底。"""
import re

from . import llm

_SYSTEM = (
    "你是「智护」平台的安全助手，服务老人、独居者、儿童、残障人士及其家属。"
    "语气温暖、耐心、简洁，用通俗中文，一次回复控制在 60 字内。"
)


def _rule_reply(text: str, name: str) -> dict | None:
    t = text or ""
    suffix = name[-2:] if name else ""

    def reply(r, chips=None):
        return {"reply": r, "chips": chips}

    if re.search(r"你好|您好|在吗|hi|hello", t, re.I):
        return reply("我在呢。我是%s你的安全助手，看到不对劲的信息、想查是不是诈骗、出门想让人照看，都可以随时叫我。" % suffix)
    if re.search(r"诈骗|骗子|短信|链接|截图|中奖|退款|医保|公安|陌生电话", t):
        return reply("听起来像可疑信息。你把短信原文、聊天截图贴给我，我帮你看看有没有典型的诈骗套路。",
                     ["帮我识别诈骗", "查看反诈中心"])
    if re.search(r"陪行|出行|出门|路线|定位|走丢|迷路", t):
        return reply("你可以在「AI 陪行」设置目的地。本机定位支持前台停留检测；路线偏离目前采用演示信号。异常会先向你确认。",
                     ["开启 AI 陪行"])
    if re.search(r"求救|救命|sos|摔倒|跌倒|出事了|不舒服|疼", t, re.I):
        return reply("如果正处于危险，请联系当地应急服务或可信赖的人。智护 SOS 仅生成事件和授权范围内的站内通知，不会代拨电话。",
                     ["紧急求助"])
    if re.search(r"睡不着|焦虑|紧张|害怕|一个人|孤单|担心", t):
        return reply("我在这里。可以先告诉我发生了什么，或联系你信任的人。如果你觉得不安全，可以打开紧急求助。",
                     ["安心呼吸"])
    if re.search(r"安全|安心|最近|怎么样|状态", t):
        return reply("请查看首页的当前状态和待确认事件。我不能仅凭这条消息判断你现在是否安全。")
    if re.search(r"你是谁|能做什么|功能|会什么", t):
        return reply("我主要做四件事：① 帮你看可疑短信/链接是不是诈骗；② 出门陪你、看着别走偏；③ 记录异常（跌倒、越界、求助）；④ 需要时把情况通知给家人。")
    return None


def respond(text: str, name: str = "") -> dict:
    rule = _rule_reply(text, name)
    if rule:
        return rule
    # 未命中规则：尝试大模型
    llm_text = llm.chat(_SYSTEM, text)
    if llm_text:
        return {"reply": llm_text, "chips": None}
    return {"reply": "收到。你可以发我一段可疑短信、或问「帮我看这条是不是诈骗」，也可以让我「开启陪行」。我陪你慢慢来。",
            "chips": None}
