# =================================================================
# Atoms-next Makefile - 多架构支持版本
# =================================================================
# 支持: AMD64 和 ARM64 架构自动检测
# 用法: make [target]
# =================================================================

.PHONY: help install install-backend install-agent-tools dev dev-backend
.PHONY: prefetch-torch build-backend-base bootstrap-backend-base build-backend build-frontend build-all build up up-dev down restart
.PHONY: logs logs-all ps status test test-unit test-integration test-cov
.PHONY: clean clean-images clean-all network setup pull push push-backend push-frontend info

# 检测系统架构
ARCH := $(shell uname -m)
ifeq ($(ARCH),x86_64)
    DOCKER_ARCH := amd64
else ifeq ($(ARCH),aarch64)
    DOCKER_ARCH := arm64
else ifeq ($(ARCH),arm64)
    DOCKER_ARCH := arm64
else
    $(error Unsupported architecture: $(ARCH))
endif

# --- 依赖安装 ---
# agent-tools 为独立包，不在 pyproject.toml 中；默认查找 ../new/agent-tools
AGENT_TOOLS_PATH ?= ../new/agent-tools

install: install-backend  ## Install backend dependencies
	@echo "✅ Backend dependencies installed"

install-agent-tools:  ## Install agent-tools into .venv (required for make dev)
	@if [ ! -d "$(AGENT_TOOLS_PATH)" ]; then \
		echo "❌ agent-tools not found at $(AGENT_TOOLS_PATH)"; \
		echo "   Set AGENT_TOOLS_PATH to your agent-tools directory, e.g.:"; \
		echo "   AGENT_TOOLS_PATH=/path/to/agent-tools make install-agent-tools"; \
		exit 1; \
	fi
	uv pip install --python .venv/bin/python "$(AGENT_TOOLS_PATH)[parse]"
	@echo "✅ agent-tools installed from $(AGENT_TOOLS_PATH)"

install-backend:  ## Install backend Python dependencies (uv)
	uv sync --no-install-project
	@$(MAKE) install-agent-tools
	@echo "✅ Backend dependencies installed"

# --- 开发模式（本地直连，无 Docker；默认关闭后端热重载，见 ATOMS_BACKEND_RELOAD）---
ATOMS_BACKEND_RELOAD ?= 0

dev: dev-backend  ## 启动 Backend 本地开发模式（端口 8001）
	@echo "💡 Frontend 请在 atoms-next-frontend 项目中运行 make dev-local"

dev-backend:  ## 仅后端（端口 8001；默认 ATOMS_BACKEND_RELOAD=0，make dev ATOMS_BACKEND_RELOAD=1 可开热重载）
	@echo "🚀 Starting Backend at http://localhost:8001"
	@cd backend && ATOMS_BACKEND_RELOAD=$(ATOMS_BACKEND_RELOAD) PYTHONPATH=. ../.venv/bin/python run.py

# Docker 配置
COMPOSE_FILE := docker-compose.$(DOCKER_ARCH).yml
DOCKER_COMPOSE := docker compose -f $(COMPOSE_FILE)
REGISTRY := crpi-zvc92t55tucy7jw0.cn-qingdao.personal.cr.aliyuncs.com
FRONTEND_BUILDER_VERSION ?= v1.0.0
FRONTEND_BUILDER_IMAGE := $(REGISTRY)/atoms/align-frontend-builder:$(FRONTEND_BUILDER_VERSION)-$(DOCKER_ARCH)
export FRONTEND_BUILDER_IMAGE

IMAGE_VERSION := v1.0.0

# 镜像标签
BACKEND_IMAGE := $(REGISTRY)/atoms/atoms-next-backend-legacy:$(IMAGE_VERSION)-$(DOCKER_ARCH)
BACKEND_BASE_VERSION ?= v1.0.1
BACKEND_BASE_IMAGE := $(REGISTRY)/atoms/atoms-next-backend-legacy-base:$(BACKEND_BASE_VERSION)-$(DOCKER_ARCH)
export BACKEND_BASE_IMAGE
FRONTEND_IMAGE := $(REGISTRY)/atoms/atoms-next-frontend:$(IMAGE_VERSION)-$(DOCKER_ARCH)

# 颜色输出
BLUE := \033[0;34m
GREEN := \033[0;32m
YELLOW := \033[1;33m
RED := \033[0;31m
NC := \033[0m # No Color

# =================================================================
# 帮助信息
# =================================================================
help:  ## 显示帮助信息
	@echo "$(BLUE)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	@echo "$(GREEN)  Atoms-next - Makefile Commands$(NC)"
	@echo "$(BLUE)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	@echo ""
	@echo "$(YELLOW)当前架构:$(NC) $(ARCH) ($(DOCKER_ARCH))"
	@echo "$(YELLOW)Compose 文件:$(NC) $(COMPOSE_FILE)"
	@echo ""
	@echo "$(BLUE)━━━ 服务管理 ━━━$(NC)"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(GREEN)%-20s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(BLUE)━━━ 示例 ━━━$(NC)"
	@echo "  make up               # 启动 Gateway"
	@echo "  make build-all        # 构建 Gateway + Backend 镜像"
	@echo "  make logs             # 查看日志"
	@echo ""
	@echo "$(BLUE)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"

# =================================================================
# 镜像构建
# =================================================================
MONOREPO_ROOT ?= /tmp
BACKEND_BASE_NAME := atoms-next-backend-legacy-base

prefetch-torch:  ## 预下载 torch wheel（build-base 前可选）
	@bash docker/scripts/prefetch-torch.sh $(MONOREPO_ROOT)

build-backend-base: prefetch-torch  ## 构建 Backend 依赖层 Base 镜像（依赖变更时才需执行）
	@echo "$(BLUE)ℹ 构建 Backend Base 镜像 (架构: $(DOCKER_ARCH))$(NC)"
	docker build -f docker/Dockerfile.base \
	  -t $(BACKEND_BASE_IMAGE) \
	  -t $(REGISTRY)/atoms/$(BACKEND_BASE_NAME):latest-$(DOCKER_ARCH) \
	  $(MONOREPO_ROOT)
	@echo "$(GREEN)✅ Backend Base 镜像构建成功$(NC)"

bootstrap-backend-base:  ## 从已有完整镜像秒级派生 base（零 pip）
	@test -n "$(SOURCE_IMAGE)" || (echo "用法: make bootstrap-backend-base SOURCE_IMAGE=.../atoms-next-backend-legacy:v1.0.2-amd64" && exit 1)
	@echo "$(BLUE)ℹ Bootstrap Base 自 $(SOURCE_IMAGE)$(NC)"
	docker build -f docker/Dockerfile.bootstrap \
	  --build-arg SOURCE_IMAGE=$(SOURCE_IMAGE) \
	  -t $(BACKEND_BASE_IMAGE) \
	  -t $(REGISTRY)/atoms/$(BACKEND_BASE_NAME):latest-$(DOCKER_ARCH) \
	  $(MONOREPO_ROOT)
	@echo "$(GREEN)✅ Bootstrap Base 成功$(NC)"

build-backend:  ## 构建 Backend Docker 镜像（薄层，FROM base）
	@echo "$(BLUE)ℹ 构建 Backend 镜像 (架构: $(DOCKER_ARCH))$(NC)"
	$(DOCKER_COMPOSE) build backend
	@echo "$(GREEN)✅ Backend 镜像构建成功$(NC)"

build-frontend:  ## 构建 Frontend Docker 镜像（生产环境 Nginx）
	@echo "$(BLUE)ℹ 构建 Frontend 镜像 (架构: $(DOCKER_ARCH))$(NC)"
	$(DOCKER_COMPOSE) build frontend
	@echo "$(GREEN)✅ Frontend 镜像构建成功$(NC)"

build-all: build-backend build-frontend  ## 构建所有 Docker 镜像（Backend + Frontend）
	@echo "$(GREEN)✅ 所有镜像构建完成$(NC)"

build: build-all  ## 构建所有镜像（build-all 的别名）

# =================================================================
# 服务管理
# =================================================================
up:  ## 启动 Gateway 服务
	@echo "$(BLUE)ℹ 启动 Gateway 服务 (架构: $(DOCKER_ARCH))$(NC)"
	$(DOCKER_COMPOSE) up -d gateway
	@echo "$(GREEN)✅ Gateway 启动成功$(NC)"
	@echo "$(BLUE)ℹ 访问地址: http://localhost:8080$(NC)"

up-dev: up  ## 启动 Gateway（Frontend 请在 atoms-next-frontend 项目中管理）
	@echo "$(GREEN)✅ Gateway 已启动$(NC)"
	@echo "$(YELLOW)📝 运行 'make logs' 查看 Gateway 日志$(NC)"
	@echo "$(YELLOW)💡 Frontend 请在 atoms-next-frontend 项目中运行: make dev 或 make up$(NC)"

down:  ## 停止所有服务
	@echo "$(YELLOW)⚠️  停止所有服务$(NC)"
	$(DOCKER_COMPOSE) down
	@echo "$(GREEN)✅ 服务已停止$(NC)"

restart: down up  ## 重启服务

# =================================================================
# 日志和状态
# =================================================================
logs:  ## 查看 Gateway 日志
	$(DOCKER_COMPOSE) logs -f gateway

logs-all:  ## 查看所有服务日志
	$(DOCKER_COMPOSE) logs -f

ps:  ## 显示运行中的 Agent Pods
	@echo "$(BLUE)━━━ Docker Compose 服务 ━━━$(NC)"
	@$(DOCKER_COMPOSE) ps
	@echo ""
	@echo "$(BLUE)━━━ Agent Pods ━━━$(NC)"
	@docker ps | grep atoms-agent || echo "没有运行中的 Agent Pods"

status: ps  ## 显示服务状态（ps 的别名）

# =================================================================
# 测试
# =================================================================
test-unit:  ## 运行单元测试
	pytest gateway/tests/unit/ -v

test-integration:  ## 运行集成测试（需要 Docker）
	pytest gateway/tests/integration/ -v

test:  ## 运行所有测试
	pytest gateway/tests/ -v

test-cov:  ## 运行测试并生成覆盖率报告
	pytest gateway/tests/ --cov=gateway/app --cov-report=html --cov-report=term
	@echo "$(GREEN)✅ 覆盖率报告: htmlcov/index.html$(NC)"

# =================================================================
# 清理
# =================================================================
clean:  ## 清理容器和卷
	@echo "$(YELLOW)⚠️  清理容器和卷$(NC)"
	$(DOCKER_COMPOSE) down -v
	@docker rm -f $$(docker ps -a | grep atoms-agent | awk '{print $$1}') 2>/dev/null || true
	@echo "$(GREEN)✅ 清理完成$(NC)"

clean-images:  ## 清理悬空镜像
	@echo "$(BLUE)🧹 清理悬空镜像...$(NC)"
	@docker image prune -f
	@echo "$(GREEN)✅ 完成$(NC)"

clean-all: clean clean-images  ## 深度清理（包括镜像）

# =================================================================
# 网络和环境
# =================================================================
network:  ## 创建 Docker 网络
	@docker network create atoms-network 2>/dev/null || echo "$(YELLOW)⚠️  网络 atoms-network 已存在$(NC)"
	@echo "$(GREEN)✅ 网络就绪$(NC)"

setup: network build-backend  ## 设置开发环境
	@echo "$(GREEN)✅ 环境准备完成！运行 'make up' 启动 Gateway$(NC)"

# =================================================================
# 镜像管理
# =================================================================

# 版本控制（可在命令行指定，例如: make push VERSION=v1.2.0）
VERSION ?= latest

pull:  ## 拉取所有镜像
	@echo "$(BLUE)ℹ 拉取镜像 (架构: $(DOCKER_ARCH))$(NC)"
	$(DOCKER_COMPOSE) pull
	@echo "$(GREEN)✅ 镜像拉取完成$(NC)"

push: push-backend push-frontend  ## 推送 Backend + Frontend 镜像（支持 VERSION=x.y.z）
	@echo "$(GREEN)✅ 镜像推送完成$(NC)"

push-backend:  ## 推送 Legacy Backend 镜像 atoms-next-backend-legacy（支持 VERSION=x.y.z）
	@echo "$(BLUE)ℹ 推送 Backend 镜像 (架构: $(DOCKER_ARCH))$(NC)"
	@if [ "$(VERSION)" != "latest" ]; then \
		echo "$(YELLOW)打 tag $(VERSION)-$(DOCKER_ARCH)...$(NC)"; \
		docker tag $(REGISTRY)/atoms/atoms-next-backend-legacy:latest-$(DOCKER_ARCH) $(REGISTRY)/atoms/atoms-next-backend-legacy:$(VERSION)-$(DOCKER_ARCH); \
	fi
	@echo "$(BLUE)推送镜像...$(NC)"
	@docker push $(REGISTRY)/atoms/atoms-next-backend-legacy:latest-$(DOCKER_ARCH)
	@if [ "$(VERSION)" != "latest" ]; then \
		docker push $(REGISTRY)/atoms/atoms-next-backend-legacy:$(VERSION)-$(DOCKER_ARCH); \
	fi
	@echo "$(GREEN)✅ Backend 镜像推送完成$(NC)"

push-frontend:  ## 推送 Frontend 镜像（支持 VERSION=x.y.z）
	@echo "$(BLUE)ℹ 推送 Frontend 镜像 (架构: $(DOCKER_ARCH))$(NC)"
	@if [ "$(VERSION)" != "latest" ]; then \
		echo "$(YELLOW)打 tag $(VERSION)-$(DOCKER_ARCH)...$(NC)"; \
		docker tag $(REGISTRY)/atoms/atoms-next-frontend:latest-$(DOCKER_ARCH) $(REGISTRY)/atoms/atoms-next-frontend:$(VERSION)-$(DOCKER_ARCH); \
	fi
	@echo "$(BLUE)推送镜像...$(NC)"
	@docker push $(REGISTRY)/atoms/atoms-next-frontend:latest-$(DOCKER_ARCH)
	@if [ "$(VERSION)" != "latest" ]; then \
		docker push $(REGISTRY)/atoms/atoms-next-frontend:$(VERSION)-$(DOCKER_ARCH); \
	fi
	@echo "$(GREEN)✅ Frontend 镜像推送完成$(NC)"

# =================================================================
# 信息显示
# =================================================================
info:  ## 显示项目信息
	@echo "$(BLUE)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	@echo "$(GREEN)  Atoms-next - 项目信息$(NC)"
	@echo "$(BLUE)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"
	@echo ""
	@echo "$(YELLOW)项目名称:$(NC)    Atoms-next"
	@echo "$(YELLOW)版本:$(NC)        $(IMAGE_VERSION)"
	@echo "$(YELLOW)系统架构:$(NC)    $(ARCH) ($(DOCKER_ARCH))"
	@echo "$(YELLOW)Compose:$(NC)     $(COMPOSE_FILE)"
	@echo "$(YELLOW)Backend:$(NC)     $(BACKEND_IMAGE)"
	@echo "$(YELLOW)Frontend:$(NC)    $(FRONTEND_IMAGE)"
	@echo ""
	@echo "$(BLUE)━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━$(NC)"

.DEFAULT_GOAL := help
