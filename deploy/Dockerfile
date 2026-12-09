# =====================================================================
#  智护 · 后端镜像（FastAPI + 前端静态托管）
#  构建上下文 = 项目根目录（deploy/ 的上一级）
#    docker build -f deploy/Dockerfile -t zhihu .
# =====================================================================
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 先装依赖，利用 Docker 缓存层
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install -r /app/backend/requirements.txt

# 复制后端 + 前端（后端会把 ../frontend 作为静态目录托管）
COPY backend /app/backend
COPY frontend /app/frontend

WORKDIR /app/backend
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
