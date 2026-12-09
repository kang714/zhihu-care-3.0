# -*- coding: utf-8 -*-
"""反诈分析引擎（规则 + 阈值，确定性、可解释）。

风险分级逻辑与前端一致：先规则引擎打分，再按阈值定级，
不因大模型输出直接决定"是否报警"（符合方案主张的工程原则）。
"""
import re
import unicodedata

from . import llm
from .seed_data import FRAUD_RULES, RISK_LEVELS

_FRAUD_SYSTEM = (
    "你是「智护」平台的反诈分析助手。基于规则引擎的评分与用户提供的可疑信息，"
    "用通俗、简短的中文（60 字内）说明风险并给出具体建议（不点链接、不转账、不透露验证码）。"
    "直接输出结论与建议，不要客套。"
)


def _llm_explanation(text: str, score: int, level_key: str, ftype: str) -> str | None:
    """让大模型基于规则评分生成更贴合的风险结论；不可用时返回 None。"""
    user = "可疑信息：%s\n规则评分：%d 分（等级 %s），识别类型：%s。请给出分析结论与建议。" % (
        text, score, level_key, ftype)
    return llm.chat(_FRAUD_SYSTEM, user)


def level_of(score: int) -> dict:
    out = RISK_LEVELS[0]
    for lv in RISK_LEVELS:
        if score >= lv["min"]:
            out = lv
    return out


def analyze_fraud(text: str) -> dict:
    normalized = unicodedata.normalize('NFKC', text or '').lower()
    normalized = re.sub(r'(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])', '', normalized)
    clauses = re.split(r'[，,。！？；;\n]|(?=但是|但请|然而|不过)', normalized)
    warning = re.compile(r'^(?:请)?(?:警惕|谨防|切勿|请勿|千万不要|不要)|诈骗(?:很多|频发|高发)')
    active_clauses = [clause for clause in clauses if not warning.search(clause.strip())]
    t = '，'.join(active_clauses)
    matched = []
    features = []

    for r in FRAUD_RULES:
        hits = [k for k in r["kw"] if k.lower() in t]
        if r['type'] == '招聘骗局' and hits == ['客服']:
            continue
        if hits:
            matched.append({"type": r["type"], "w": r["w"], "tip": r["tip"], "hits": hits})
            features.append({"tag": "命中模式",
                             "txt": "“%s”——关键词：%s" % (r["type"], "、".join(hits[:3]))})

    # Require an actionable request, not just a service or payment-related noun.
    def add_pattern(kind, weight, tip, hits):
        matched.append({'type': kind, 'w': weight, 'tip': tip, 'hits': hits})
        features.append({'tag': '行为组合', 'txt': tip})

    code = re.search(r'验证码|动态密码|(?:六|6)位(?:校验)?数字', t)
    disclosure = re.search(r'发(?:送)?(?:给)?我|告诉我|提供|发送|发给', t)
    if code and disclosure:
        add_pattern('索取验证信息', 40, '对方要求交出验证信息，请不要提供。', [code.group()])
    if re.search(r'礼品卡|充值卡|卡密', t) and re.search(r'换成|购买|买|发我|发送|发给', t):
        add_pattern('礼品卡或卡密付款', 45, '要求用礼品卡或卡密付款，需要独立核实。', ['卡密付款'])
    if re.search(r'入侵|病毒|远程', t) and re.search(r'把钱|付.*费|转账|汇款', t):
        add_pattern('远程技术支持收费', 40, '以设备故障为由要求付款或远程操作，请核实服务身份。', ['远程', '付款'])
    if len(active_clauses) < len(clauses):
        features.append({'tag': '提醒语境', 'txt': '已区分劝阻提醒与仍在要求执行的动作；提醒措辞本身不能证明来源可信。'})

    has_link = bool(re.search(r"(https?://|www\.|\.top\b|\.cn\b|\.cc\b|短链接)", t))
    has_money = bool(re.search(r"(转账|汇款|银行卡|账户|保证金|押金|验证码|密码)", t))

    if has_link:
        features.append({"tag": "可疑链接", "txt": "文本中含疑似钓鱼链接，陌生链接不要点。"})
    if has_money:
        features.append({"tag": "资金相关", "txt": "涉及转账、账户或验证码，属于高危信号。"})

    if not matched:
        score = 24 if has_link else (20 if has_money else 8)
        features.append({"tag": "结论", "txt": "未发现典型诈骗关键词，建议保持警惕，不轻易提供个人信息。"})
    else:
        score = 12 + sum(m["w"] for m in matched) + (8 if len(matched) >= 2 else 0)
        score = min(87, score)  # 文本可疑信息最高为高风险；紧急级留给明确求助。

    level = level_of(score)
    ftype = "、".join(m["type"] for m in matched) if matched else "未发现明显风险"

    if level["key"] in ("high", "urgent"):
        explanation = ("这条内容出现了多个典型诈骗特征，属于高风险。请"
                       "不要点击链接、不要转账、不要透露验证码，并尽快通过官方渠道核实。")
    elif level["key"] == "focus":
        explanation = "内容里有可疑之处，但还不足以确定是诈骗。建议先不回应、不点链接，多留个心眼。"
    else:
        explanation = "暂未发现明显诈骗特征。不过涉及陌生人或资金时，依然要谨慎。"

    # 大模型增强结论（外部 API 优先 → Ollama 兜底）；失败则保留规则结论
    ai_explain = _llm_explanation(text, score, level["key"], ftype)
    if ai_explain:
        explanation = ai_explain

    agent_steps = [
        {"name": "感知分析 Agent", "tone": "primary",
         "desc": ("OCR / 文本解析完成，识别出 %d 类风险关键词。" % len(matched)) if matched
                else "文本解析完成，未发现典型诈骗关键词。"},
        {"name": "风险分析 Agent", "tone": "accent",
         "desc": ("匹配到：%s。" % ftype) if matched else "未命中已知诈骗模式，综合链接、资金等特征评估。"},
        {"name": "决策 Agent", "tone": ("high" if level["key"] in ("high", "urgent") else "focus"),
         "desc": "结合个人画像与风险阈值，综合得分 %d，定为「%s」。" % (score, level["label"])},
        {"name": "处置 Agent", "tone": "ok",
         "desc": matched[0]["tip"] if matched else "低分不代表一定安全，涉及资金或身份信息请独立核实来源。"},
    ]

    return {
        "score": score, "level": level, "type": ftype, "features": features,
        "explanation": explanation, "agentSteps": agent_steps,
        "matched": matched, "hasLink": has_link,
        "aiEnhanced": bool(ai_explain),
    }
