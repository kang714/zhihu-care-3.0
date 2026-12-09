# -*- coding: utf-8 -*-
"""大模型封装：外部 API 优先，Ollama 本地模型兜底。

调用优先级：外部 OpenAI 兼容接口 → Ollama 本地模型 → None（调用方回退内置规则）。
"""
import httpx

from ..config import settings


def _external_available() -> bool:
    return bool(settings.llm_enabled and settings.llm_api_key and settings.llm_base_url)


def _ollama_available() -> bool:
    return bool(settings.ollama_enabled and settings.ollama_base_url and settings.ollama_model)


def chat_external(system: str, user: str) -> str | None:
    """调用外部 OpenAI 兼容接口；失败或未配置返回 None。"""
    if not _external_available():
        return None
    try:
        resp = httpx.post(
            settings.llm_base_url.rstrip("/") + "/chat/completions",
            headers={"Authorization": "Bearer " + settings.llm_api_key,
                     "Content-Type": "application/json"},
            json={
                "model": settings.llm_model,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}],
                "temperature": 0.4,
            },
            timeout=15.0,
        )
        data = resp.json()
        content = (data.get("choices") or [{}])[0].get("message", {}).get("content")
        return content or None
    except Exception:
        return None


def chat_ollama(system: str, user: str) -> str | None:
    """调用 Ollama 本地模型；失败或未配置返回 None。"""
    if not _ollama_available():
        return None
    try:
        resp = httpx.post(
            settings.ollama_base_url.rstrip("/") + "/api/chat",
            headers={"Content-Type": "application/json"},
            json={
                "model": settings.ollama_model,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}],
                "stream": False,
            },
            timeout=120.0,  # 本地模型（尤其 CPU 推理）可能较慢
        )
        data = resp.json()
        content = (data.get("message") or {}).get("content")
        return content or None
    except Exception:
        return None


def chat(system: str, user: str) -> str | None:
    """优先外部 API，其次 Ollama 本地模型；两者都失败返回 None，调用方回退内置规则。"""
    return chat_external(system, user) or chat_ollama(system, user)


_OCR_SYSTEM = (
    "你是中文文本校对助手。用户给出的文本来自图片 OCR 或语音转写，"
    "其中可能存在错别字、形近字误识、多余空格、标点错误或漏字。"
    "请在不改变原意、不添油加醋的前提下，修正明显的识别错误，输出干净通顺的中文原文。"
    "只输出校对后的文本，不要任何解释、不要加引号、不要改写语气。"
)


def correct_ocr(text: str) -> str | None:
    """用大模型校对 OCR/语音识别文本；模型不可用或失败时返回 None，调用方回退原文。"""
    return chat(_OCR_SYSTEM, text)


def asr_available() -> bool:
    """语音转文本是否可用：复用外部大模型的 base_url 与 api_key，且配置了 ASR 模型。"""
    return _external_available() and bool(settings.asr_model)


def transcribe_audio(audio: bytes) -> str | None:
    """调用智谱语音转文本 glm-asr-2512；失败或未配置返回 None。

    音频需为 wav/mp3，时长 ≤ 30 秒；前端已限制为 15 秒以内的 16kHz WAV。
    """
    if not asr_available():
        return None
    try:
        resp = httpx.post(
            settings.llm_base_url.rstrip("/") + "/audio/transcriptions",
            headers={"Authorization": "Bearer " + settings.llm_api_key},
            files={"file": ("voice.wav", audio, "audio/wav")},
            data={"model": settings.asr_model},
            timeout=30.0,
        )
        data = resp.json()
        return (data.get("text") or "").strip() or None
    except Exception:
        return None


def is_available() -> bool:
    return _external_available() or _ollama_available()
