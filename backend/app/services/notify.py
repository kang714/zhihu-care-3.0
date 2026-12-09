# -*- coding: utf-8 -*-
"""多渠道通知：站内（数据库）+ 短信 + 语音电话。

短信与语音为可插拔外部通道：在 .env 中填入对应服务商/网关配置后自动启用，
未配置时静默跳过（仅站内通知）。任何外部调用失败都不会影响主流程。
"""
import urllib.parse

import httpx

from ..config import settings


def _normalize_phone(phone: str) -> str | None:
    """提取 11 位大陆手机号；演示档案中的脱敏号码（含 *）返回 None。"""
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    return digits if len(digits) == 11 else None


def sms_enabled() -> bool:
    return bool(settings.sms_enabled and settings.sms_url)


def send_sms(phone: str, content: str) -> bool:
    """通过配置的短信网关发送短信；未配置或失败返回 False。"""
    p = _normalize_phone(phone)
    if not p or not sms_enabled():
        return False
    url = settings.sms_url.replace("{phone}", p).replace("{content}", urllib.parse.quote(content))
    headers = {"Authorization": "Bearer " + settings.sms_token} if settings.sms_token else {}
    try:
        if settings.sms_method.upper() == "GET":
            resp = httpx.get(url, headers=headers, timeout=8.0)
        elif settings.sms_content_type == "json":
            resp = httpx.post(url, json={"phone": p, "content": content}, headers=headers, timeout=8.0)
        else:
            resp = httpx.post(url, data={"phone": p, "content": content}, headers=headers, timeout=8.0)
        return resp.status_code < 400
    except Exception:
        return False


def call_enabled() -> bool:
    return bool(settings.call_enabled and settings.call_url)


def make_call(phone: str, content: str) -> bool:
    """通过配置的语音通知接口发起电话提醒；未配置或失败返回 False。"""
    p = _normalize_phone(phone)
    if not p or not call_enabled():
        return False
    url = settings.call_url.replace("{phone}", p).replace("{content}", urllib.parse.quote(content))
    headers = {"Authorization": "Bearer " + settings.call_token} if settings.call_token else {}
    try:
        resp = httpx.post(url, json={"phone": p, "content": content}, headers=headers, timeout=10.0)
        return resp.status_code < 400
    except Exception:
        return False
