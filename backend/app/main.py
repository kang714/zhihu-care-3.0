# -*- coding: utf-8 -*-
"""智护 · 应用入口（FastAPI）。"""
import os
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi import HTTPException

from .config import settings
from .database import SessionLocal, init_db
from .routers import ai, auth, devices, events, members, stats
from .seed import seed_if_empty
from . import care_models
from .routers import care

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # backend/
ROOT = os.path.dirname(BACKEND_DIR)  # 项目根
FRONTEND_DIR = os.path.join(ROOT, "frontend")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_if_empty(db)
        care.bootstrap(db)
    finally:
        db.close()
    async def timer():
        while True:
            await asyncio.sleep(1)
            await asyncio.to_thread(care.tick)
    task = asyncio.create_task(timer())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="智护 · 主动安全守护平台 API", version=settings.version, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.cors_origins == "*" else settings.cors_origins.split(","),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(care.router)


@app.get("/api/health")
def health():
    return {"ok": True, "app": settings.app_name, "version": settings.version}


# ---------- 静态托管（前端） ----------
@app.get("/")
def index():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/{path:path}")
def static_files(path: str):
    if path.startswith('api/'):
        raise HTTPException(404, '接口不存在')
    full = os.path.abspath(os.path.join(FRONTEND_DIR, path))
    front = os.path.abspath(FRONTEND_DIR)
    if os.path.isfile(full) and os.path.commonpath([front, full]) == front:
        return FileResponse(full)
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
