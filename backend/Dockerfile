# next-legacy 业务薄层 — 依赖 docker/Dockerfile.base 预构建的 base
# Build context: monorepo 根 /tmp
ARG BASE_IMAGE=crpi-zvc92t55tucy7jw0.cn-qingdao.personal.cr.aliyuncs.com/atoms/atoms-next-backend-legacy-base:v1.0.1-amd64
FROM ${BASE_IMAGE}

COPY next-legacy/backend/ ./backend/

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "info"]
