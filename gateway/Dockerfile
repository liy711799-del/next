FROM python:3.11-slim

# Configure APT and pip to use Tsinghua mirror for speed
# Detect Debian codename and configure mirror accordingly
RUN DEBIAN_CODENAME=$(cat /etc/os-release | grep VERSION_CODENAME | cut -d= -f2) && \
    rm -f /etc/apt/sources.list.d/* && \
    echo "deb https://mirrors.tuna.tsinghua.edu.cn/debian/ ${DEBIAN_CODENAME} main" > /etc/apt/sources.list && \
    echo "deb https://mirrors.tuna.tsinghua.edu.cn/debian/ ${DEBIAN_CODENAME}-updates main" >> /etc/apt/sources.list && \
    echo "deb https://mirrors.tuna.tsinghua.edu.cn/debian-security ${DEBIAN_CODENAME}-security main" >> /etc/apt/sources.list && \
    pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple

# Install curl for healthcheck
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app/gateway

# Copy and install dependencies
# Note: build context is project root
COPY gateway/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code (required for shared modules)
COPY backend/ /app/backend/

# Copy gateway application code
COPY gateway/app/ ./app/
COPY gateway/run.py ./

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s \
    CMD curl -f http://localhost:8080/health || exit 1

CMD ["python", "run.py"]
