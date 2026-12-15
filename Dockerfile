# 一個映像同時提供前端與後端（公開示範版與地端版共用）。
# 建置：docker build -t talentlens .
# 執行：docker run -p 8000:8000 -v "$PWD/data:/app/data" --env-file .env talentlens

# 1) 建置前端
FROM node:22-alpine AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2) 後端執行環境
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY --from=frontend /src/frontend/dist ./frontend/dist
RUN mkdir -p /app/data && chmod 700 /app/data
EXPOSE 8000
# 只信任前面的反向代理（Render 或地端 Nginx）送來的 X-Forwarded-For；Cookie 預設 Secure
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips=* --no-server-header"]
