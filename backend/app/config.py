# -*- coding: utf-8 -*-
"""应用配置：全部通过环境变量 / .env 覆盖，生产部署友好。"""
from functools import lru_cache
import secrets
from pydantic import Field

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "智护"
    app_sub: str = "基于AI多模态感知与智能体协同的重点人群主动安全守护平台"
    version: str = "3.0"

    # 安全
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 天

    # 数据库（默认 SQLite 零配置；生产设 DATABASE_URL 指向 PostgreSQL）
    database_url: str = "sqlite:///./zhihu_v3.db"

    # CORS
    cors_origins: str = "*"

    # 大模型（OpenAI 兼容接口，通义/文心/DeepSeek 均可）
    llm_enabled: bool = False
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"

    # 语音转文本（智谱 glm-asr-2512，与 LLM 共用 base_url 与 api_key）
    asr_model: str = "glm-asr-2512"

    # 通知渠道：短信 / 语音电话（未配置则只发站内通知，不报错）
    sms_enabled: bool = False
    sms_url: str = ""            # 短信网关 HTTP 接口，支持 {phone} {content} 占位符
    sms_method: str = "POST"     # GET | POST
    sms_content_type: str = "form"  # form | json
    sms_token: str = ""          # 可选：Authorization: Bearer <token>
    call_enabled: bool = False
    call_url: str = ""           # 语音通知接口，支持 {phone} {content} 占位符
    call_token: str = ""

    # Ollama 本地模型（外部 API 不可用时的兜底）
    ollama_enabled: bool = False
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "deepseek-r1:7b"

    # 静态前端目录
    frontend_dir: str = "../frontend"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
